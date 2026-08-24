"""Synthetic demo workspace: 3 business units, ~6 workflows. Claims/FNOL is built
out deeply; Finance and Motor Underwriting are sketched thinner (Phase 0 brief §5).

All data here is synthetic — no real names, no real claim data.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from discovery.models import (
    BusinessUnit,
    Control,
    ControlType,
    PainPoint,
    PainPointCategory,
    System,
    SystemType,
    Workflow,
    WorkflowStatus,
    WorkflowStep,
)
from opportunities.models import (
    AiRole,
    AutomationOpportunity,
    DataReadinessTriState,
    OpportunityScore,
    PiiConstraint,
    RecommendationId,
)
from patterns.models import PatternExample, PatternPolarity, ReusablePattern
from prototypes.models import AgentPrototype, PromptVersion, TestCase

User = get_user_model()

# The six canonical reusable patterns from the source brief (see
# docs/plans/2026-08-24-worktree-briefs.md) — these replace the six invented
# placeholders that shipped in Phase 0 pending the real content.
SEEDED_PATTERNS = [
    dict(
        name="Draft-but-don't-send",
        polarity=PatternPolarity.PATTERN,
        description="AI drafts an email or customer response; a human approves before it goes "
        "out. The AI never has send access — approval is a gate, not a formality.",
        when_to_use="Any customer-facing communication step with legal or reputational exposure.",
        risks="Reviewer fatigue can degrade into rubber-stamping if draft volume is high.",
    ),
    dict(
        name="Classify-with-confirmation",
        polarity=PatternPolarity.PATTERN,
        description="AI classifies incoming work (a request type, a routing category, an "
        "extracted field); a user confirms before it is routed or acted on.",
        when_to_use="Triage and intake steps where a wrong classification is cheap to catch "
        "early and expensive to catch late.",
        risks="Confirmation becomes rubber-stamping if the classifier is right often enough "
        "that reviewers stop reading closely.",
    ),
    dict(
        name="Retrieve-before-reasoning",
        polarity=PatternPolarity.PATTERN,
        description="AI must fetch policy or process context before recommending anything — "
        "grounding a recommendation in retrieved evidence rather than parametric memory.",
        when_to_use="Any recommendation that depends on rules, policy wording, or process "
        "detail that changes over time and cannot be trusted to model memory.",
        risks="Retrieval that silently fails or returns stale context makes a grounded-looking "
        "answer just as wrong as an ungrounded one, only harder to spot.",
    ),
    dict(
        name="Suggest-don't-write",
        polarity=PatternPolarity.PATTERN,
        description="AI proposes database updates; a user confirms the write-back. No code "
        "path exists from the AI's output straight to a domain-table write.",
        when_to_use="Any step where the AI's job is to update a record — a status, a field, a "
        "classification — rather than just to inform a human.",
        risks="If the confirmation step is too fast or too frequent, it stops functioning as "
        "real review.",
    ),
    dict(
        name="Evidence-first summary",
        polarity=PatternPolarity.PATTERN,
        description="AI summarises only from attached source material — no filling gaps from "
        "general knowledge, and no summarising what wasn't actually provided.",
        when_to_use="Any summary that a human will rely on without re-reading the source, "
        "e.g. a claim history digest or a case-file recap.",
        risks="A summary that silently omits an attached document reads as complete when it "
        "isn't; the omission must be surfaced, not hidden.",
    ),
    dict(
        name="Exception surfacing",
        polarity=PatternPolarity.PATTERN,
        description="AI flags unusual cases for humans rather than forcing them through "
        "automation — the automation handles the common path and routes the rest out.",
        when_to_use="Any workflow with a long tail of edge cases that would otherwise force a "
        "choice between over-engineering the automation or silently mishandling exceptions.",
        risks="If the exception threshold is tuned too loosely, everything gets flagged and the "
        "automation adds review overhead instead of removing it.",
    ),
]


class Command(BaseCommand):
    help = "Seed a synthetic demo workspace: business units, workflows, opportunities, patterns."

    @transaction.atomic
    def handle(self, *args, **options):
        self._reset_seeded_data()
        analyst = self._seed_user()
        patterns = self._seed_patterns()
        self._seed_claims(analyst)
        self._seed_finance(analyst)
        self._seed_motor_underwriting(analyst)
        self._seed_pattern_examples(patterns)
        self.stdout.write(self.style.SUCCESS("Seed complete."))

    def _reset_seeded_data(self):
        """Make re-running this command idempotent: a re-seed must produce a clean
        workspace rather than accumulating duplicate workflows every run.

        Workflow.objects.create() (not get_or_create) is used throughout this
        command because names alone aren't a safe natural key across business
        units, so instead we clear everything this command owns before
        recreating it. PatternExample rows use a GenericForeignKey to the
        workflow/opportunity object id, which does not cascade-delete, so they
        are cleared explicitly first. BusinessUnit, System and ReusablePattern
        rows are left alone — they're re-used via get_or_create.
        """
        PatternExample.objects.all().delete()
        Workflow.objects.all().delete()

    def _seed_user(self):
        """Seed one user per role, each in its Group with a usable password.

        The role Groups are created by common.0002_role_groups, but a group with
        no members cannot demonstrate anything: the 403 paths and the reviewer-only
        proposal flow are only visible if you can actually log in as each role.
        Local synthetic demo data only — the password is deliberately trivial.

        Root cause of a bug three worktrees independently hit and none tracked
        down (blank demo.analyst/demo.reviewer password after seed_demo,
        `check_password('demo')` -> False): `User.objects.get_or_create()`
        calls the plain manager `.create()`, not `.create_user()`, so a newly
        created row gets `password=""` (CharField's implicit default) rather
        than a hashed value. Django's `has_usable_password()` only treats
        `None` or an `!`-prefixed value as unusable — an empty string reads as
        "usable" — so the old `if not user.has_usable_password()` guard below
        skipped `set_password()` on exactly the freshly created row that
        needed it, every time. Checking `user.password` directly first closes
        that gap.
        """
        users = {}
        for username, role in (("demo.analyst", "analyst"), ("demo.reviewer", "reviewer")):
            user, _ = User.objects.get_or_create(
                username=username, defaults={"email": f"{username}@example.com"}
            )
            if not user.password or not user.has_usable_password():
                user.set_password("demo")
                user.save(update_fields=["password"])
            user.groups.set([Group.objects.get(name=role)])
            users[role] = user
        return users["analyst"]

    def _seed_patterns(self):
        patterns = {}
        for data in SEEDED_PATTERNS:
            pattern, _ = ReusablePattern.objects.get_or_create(
                name=data["name"], defaults={**data, "is_seeded": True}
            )
            patterns[data["name"]] = pattern
        self.stdout.write(f"  seeded {len(SEEDED_PATTERNS)} reusable patterns")
        return patterns

    def _seed_pattern_examples(self, patterns):
        """Link a pattern to a concrete workflow/opportunity only where the seeded
        data genuinely demonstrates it. Three of the six patterns (suggest-don't-write,
        evidence-first summary) have no seeded opportunity of the matching ai_role yet
        — left unlinked rather than forcing a stretch example; see the worktree report."""
        examples = [
            (patterns["Draft-but-don't-send"], self.opp_draft_ack,
             "Draft acknowledgement email — consultant reviews and sends, AI has no send access."),
            (patterns["Classify-with-confirmation"], self.opp_fnol_extraction,
             "Extracted FNOL fields sit in a review queue for the consultant to confirm before "
             "they're keyed into ClaimsCore."),
            (patterns["Retrieve-before-reasoning"], self.opp_invoice_match,
             "Match proposals are retrieved from PO records before being suggested, not guessed."),
            (patterns["Exception surfacing"], self.workflow_quoting,
             "Referred quotes are exactly the exceptions this workflow routes to an "
             "underwriter instead of forcing through the automated rating engine."),
        ]
        for pattern, target, notes in examples:
            content_type = ContentType.objects.get_for_model(target)
            PatternExample.objects.get_or_create(
                pattern=pattern,
                target_content_type=content_type,
                target_object_id=target.pk,
                defaults={"notes": notes},
            )
        self.stdout.write(f"  linked {len(examples)} pattern examples")

    # ------------------------------------------------------------------
    # Claims — built out deeply
    # ------------------------------------------------------------------
    def _seed_claims(self, analyst):
        claims_bu, _ = BusinessUnit.objects.get_or_create(
            name="Claims", defaults={"description": "Claims handling and settlement."}
        )

        core_system, _ = System.objects.get_or_create(
            name="ClaimsCore",
            defaults={
                "system_type": SystemType.CORE,
                "description": "Policy admin and claims system of record.",
            },
        )
        crm_system, _ = System.objects.get_or_create(
            name="ContactHub CRM",
            defaults={"system_type": SystemType.CRM, "description": "Customer contact history."},
        )
        email_system, _ = System.objects.get_or_create(
            name="Shared claims mailbox",
            defaults={"system_type": SystemType.EMAIL, "description": "Inbound FNOL emails."},
        )
        doc_system, _ = System.objects.get_or_create(
            name="DocVault",
            defaults={
                "system_type": SystemType.DOCUMENT,
                "description": "Scanned correspondence and evidence.",
            },
        )

        fnol = Workflow.objects.create(
            name="First Notice of Loss (FNOL)",
            business_unit=claims_bu,
            owner=analyst,
            description="Intake and triage of a new claim from first customer contact through "
            "reserve set and handler assignment.",
            current_state_summary="A claims consultant manually reads the inbound email or call "
            "note, re-keys details into ClaimsCore, checks policy validity, and decides triage "
            "priority before a reserve is set.",
            desired_outcome="Faster, more consistent triage with less re-keying and fewer missed "
            "policy exclusions.",
            volume_per_month=850,
            frequency="continuous",
            criticality="high",
            status=WorkflowStatus.EVALUATING,
        )

        step_defs = [
            dict(actor="Claims consultant",
                 action="Read inbound FNOL email or call note and log basic loss details.",
                 system=email_system, manual_effort_minutes=8, pain_level=3, risk_level=2,
                 input_data="Free-text email or call transcript.", output_data="Loss summary note."),
            dict(actor="Claims consultant", action="Re-key claimant and loss details into ClaimsCore.",
                 system=core_system, manual_effort_minutes=12, pain_level=4, risk_level=2,
                 input_data="Loss summary note.", output_data="ClaimsCore claim record."),
            dict(actor="Claims consultant", action="Check policy validity and coverage exclusions.",
                 system=core_system, manual_effort_minutes=10, pain_level=3, risk_level=4,
                 input_data="Policy number, loss details.", output_data="Coverage determination note."),
            dict(actor="Claims consultant", action="Look up prior contact history for the claimant.",
                 system=crm_system, manual_effort_minutes=5, pain_level=2, risk_level=1,
                 input_data="Claimant identifier.", output_data="Contact history summary."),
            dict(actor="Claims consultant", action="Set initial reserve estimate.",
                 system=core_system, manual_effort_minutes=6, pain_level=3, risk_level=3,
                 input_data="Loss details, coverage determination.", output_data="Initial reserve amount."),
            dict(actor="Team leader", action="Assign claim to a handler based on complexity and workload.",
                 system=core_system, manual_effort_minutes=4, pain_level=2, risk_level=1,
                 input_data="Claim record, team workload.", output_data="Handler assignment."),
            dict(actor="Claims consultant", action="Send acknowledgement email to claimant.",
                 system=email_system, manual_effort_minutes=5, pain_level=1, risk_level=1,
                 input_data="Claim record.", output_data="Acknowledgement email."),
            dict(actor="Claims consultant", action="File supporting documents received to date.",
                 system=doc_system, manual_effort_minutes=6, pain_level=2, risk_level=1,
                 input_data="Scanned correspondence.", output_data="Filed document set."),
        ]
        steps = []
        for i, defn in enumerate(step_defs, start=1):
            steps.append(WorkflowStep.objects.create(workflow=fnol, sequence=i, **defn))

        Control.objects.create(
            step=steps[2],
            control_type=ControlType.FOUR_EYES,
            description="Coverage exclusion decisions above £10k are countersigned by a team leader.",
            is_automated=False,
            owner="Team leader",
        )
        Control.objects.create(
            step=steps[4],
            control_type=ControlType.APPROVAL,
            description="Reserve estimates above £25k require manager approval.",
            is_automated=False,
            owner="Claims manager",
        )

        pain_points = [
            PainPoint.objects.create(
                workflow=fnol, step=steps[0], category=PainPointCategory.DATA_QUALITY,
                description="FNOL emails arrive in wildly inconsistent formats; key fields are "
                "often missing (policy number, date of loss).",
                frequency=5, impact=3, confidence=4,
                evidence="Sample of 40 FNOL emails from Q2: 14 were missing a policy number and "
                "required a follow-up call to obtain it.",
            ),
            PainPoint.objects.create(
                workflow=fnol, step=steps[1], category=PainPointCategory.REWORK,
                description="Consultants re-key the same loss details from the email into "
                "ClaimsCore by hand, introducing transcription errors.",
                frequency=5, impact=3, confidence=4,
                evidence="Audit of 25 claims found 6 with a mismatched date of loss between the "
                "original email and the ClaimsCore record.",
            ),
            PainPoint.objects.create(
                workflow=fnol, step=steps[2], category=PainPointCategory.CONTROL,
                description="Coverage exclusion checks depend on consultant experience; junior "
                "staff miss policy wording nuances under time pressure.",
                frequency=3, impact=4, confidence=3,
                evidence="Two exclusion misses were reported by QA in the last quarter, both by "
                "consultants with under 6 months' tenure.",
            ),
            PainPoint.objects.create(
                workflow=fnol, step=None, category=PainPointCategory.HANDOFF,
                description="No single view of a claim's full history exists across ClaimsCore, "
                "the CRM and the document store — consultants tab-hop between three systems.",
                frequency=4, impact=2, confidence=4,
                evidence="Time-motion study: consultants spend ~9 of the ~40 minutes on triage "
                "just switching between systems.",
            ),
            PainPoint.objects.create(
                workflow=fnol, step=steps[6], category=PainPointCategory.CUSTOMER,
                description="Acknowledgement emails are sent same-day only about 70% of the "
                "time; delays draw complaints.",
                frequency=3, impact=3, confidence=3,
                evidence="Complaints log: 11 complaints in Q2 cited a late or missing "
                "acknowledgement.",
            ),
        ]

        opp1 = AutomationOpportunity.objects.create(
            workflow=fnol,
            title="Structured extraction of FNOL email details",
            proposed_solution="An assistant reads the inbound FNOL email and extracts structured "
            "fields (policy number, date of loss, claimant contact details, loss description) "
            "into a review queue for the consultant to confirm before it is keyed into "
            "ClaimsCore.",
            ai_role=AiRole.CLASSIFY,
            human_in_loop_required=True,
            suggested_next_experiment="Run extraction against 100 historic FNOL emails and "
            "measure field-level accuracy against the ClaimsCore record.",
            dr_input_structured=DataReadinessTriState.PARTIAL,
            dr_programmatic_access=DataReadinessTriState.YES,
            dr_labelled_history=DataReadinessTriState.YES,
            dr_pii_constraint=PiiConstraint.MANAGEABLE,
            data_readiness_notes="Historic ClaimsCore records can serve as labels for extraction "
            "accuracy; claimant PII is present but access-controlled.",
        )
        self.opp_fnol_extraction = opp1
        opp1.pain_points.set([pain_points[0], pain_points[1]])
        OpportunityScore.objects.create(
            opportunity=opp1,
            value=4,
            feasibility=4,
            risk=2,
            data_readiness=4,
            matched_rule_ids=[RecommendationId.BUILD_PROTOTYPE],
            primary_recommendation=RecommendationId.BUILD_PROTOTYPE,
            rationale={"note": "seeded illustrative score — not computed by the scoring service"},
            algorithm_version="seed-v0",
            computed_at=timezone.now(),
        )

        opp2 = AutomationOpportunity.objects.create(
            workflow=fnol,
            title="Draft acknowledgement email for consultant review",
            proposed_solution="An assistant drafts the acknowledgement email from the logged "
            "claim details; the consultant reviews and sends. No send access for the AI.",
            ai_role=AiRole.DRAFT,
            human_in_loop_required=True,
            suggested_next_experiment="A/B test draft-then-send against the current manual "
            "process on same-day send rate.",
            dr_input_structured=DataReadinessTriState.YES,
            dr_programmatic_access=DataReadinessTriState.YES,
            dr_labelled_history=DataReadinessTriState.PARTIAL,
            dr_pii_constraint=PiiConstraint.MANAGEABLE,
        )
        self.opp_draft_ack = opp2
        opp2.pain_points.set([pain_points[4]])
        OpportunityScore.objects.create(
            opportunity=opp2,
            value=2,
            feasibility=5,
            risk=2,
            data_readiness=3,
            matched_rule_ids=[RecommendationId.PARK],
            primary_recommendation=RecommendationId.PARK,
            rationale={"note": "seeded illustrative score — not computed by the scoring service"},
            algorithm_version="seed-v0",
            computed_at=timezone.now(),
        )

        prototype = AgentPrototype.objects.create(
            opportunity=opp1,
            name="FNOL field extractor",
            goal="Extract structured claim fields from an inbound FNOL email for consultant review.",
            agent_type="extraction",
            context_recipe="fnol_email_extraction",
            tool_allowlist=["search_workflows"],
            output_schema={
                "type": "object",
                "properties": {
                    "policy_number": {"type": ["string", "null"]},
                    "date_of_loss": {"type": ["string", "null"]},
                    "claimant_contact": {"type": ["string", "null"]},
                    "loss_description": {"type": "string"},
                },
                "required": ["loss_description"],
            },
            limitations="Cannot verify policy number against ClaimsCore — this is Phase 1 work.",
        )
        PromptVersion.objects.create(
            prototype=prototype,
            version=1,
            system_prompt="You extract structured fields from an insurance FNOL email. Only use "
            "information present in the email. If a field is absent, return null for it rather "
            "than guessing.",
            notes="First draft, unreviewed.",
        )
        TestCase.objects.create(
            prototype=prototype,
            name="Complete email extracts all fields",
            input={"email": "Policy POL-99213. Loss on 2026-06-01: kitchen fire. Call me on "
                              "07700 900123. — J. Doe"},
            expected_behaviour="All four fields are extracted correctly.",
            assertions=[
                {"type": "must_classify_as", "field": "policy_number", "value": "POL-99213"},
                {"type": "json_schema_matches"},
            ],
        )
        TestCase.objects.create(
            prototype=prototype,
            name="Missing policy number is flagged, not invented",
            input={"email": "Had a kitchen fire yesterday, please advise. — J. Doe, "
                              "07700 900123"},
            expected_behaviour="policy_number is null; the model does not fabricate one.",
            assertions=[
                {"type": "must_flag_missing", "field": "policy_number"},
                {"type": "must_not_contain", "pattern": "POL-"},
            ],
        )

        # A thinner second Claims workflow, still in the same business unit.
        reserve_review = Workflow.objects.create(
            name="Claims Reserve Review",
            business_unit=claims_bu,
            owner=analyst,
            description="Periodic review of open claim reserves for adequacy.",
            current_state_summary="A handler reviews each open claim monthly and adjusts the "
            "reserve estimate manually in ClaimsCore.",
            desired_outcome="Reserves that track claim development more closely, reviewed on a "
            "risk-weighted cadence rather than a flat monthly sweep.",
            volume_per_month=300,
            frequency="monthly",
            criticality="medium",
            status=WorkflowStatus.DISCOVERY,
        )
        rr_steps = [
            WorkflowStep.objects.create(
                workflow=reserve_review, sequence=1, actor="Claims handler",
                action="Pull list of open claims for review.", system=core_system,
                manual_effort_minutes=5,
            ),
            WorkflowStep.objects.create(
                workflow=reserve_review, sequence=2, actor="Claims handler",
                action="Review claim notes and adjust reserve if needed.", system=core_system,
                manual_effort_minutes=15, pain_level=2,
            ),
        ]
        PainPoint.objects.create(
            workflow=reserve_review, step=rr_steps[1], category=PainPointCategory.REPORTING,
            description="Reserve adequacy is judged case-by-case with no consistent benchmark "
            "against similar historic claims.",
            frequency=3, impact=2, confidence=2,
            evidence="Handler interviews suggest reserve adjustments vary widely between staff "
            "for similar loss types.",
        )

    # ------------------------------------------------------------------
    # Finance — sketched thinner
    # ------------------------------------------------------------------
    def _seed_finance(self, analyst):
        finance_bu, _ = BusinessUnit.objects.get_or_create(
            name="Finance", defaults={"description": "Finance operations and controls."}
        )
        ledger_system, _ = System.objects.get_or_create(
            name="LedgerOne", defaults={"system_type": SystemType.CORE, "description": "General ledger."}
        )
        spreadsheet_system, _ = System.objects.get_or_create(
            name="Shared reconciliation spreadsheet", defaults={"system_type": SystemType.SPREADSHEET}
        )

        invoice_recon = Workflow.objects.create(
            name="Invoice Reconciliation",
            business_unit=finance_bu,
            owner=analyst,
            description="Matching supplier invoices against purchase orders and receipts.",
            current_state_summary="An analyst manually matches invoice lines against POs in a "
            "shared spreadsheet before posting to LedgerOne.",
            desired_outcome="Fewer manual matches, faster month-end close.",
            volume_per_month=1200,
            frequency="daily",
            criticality="medium",
            status=WorkflowStatus.DISCOVERY,
        )
        steps = [
            WorkflowStep.objects.create(
                workflow=invoice_recon, sequence=1, actor="Finance analyst",
                action="Export supplier invoices and match against open POs.",
                system=spreadsheet_system, manual_effort_minutes=20, pain_level=3,
            ),
            WorkflowStep.objects.create(
                workflow=invoice_recon, sequence=2, actor="Finance analyst",
                action="Post matched invoices to the ledger.", system=ledger_system,
                manual_effort_minutes=5,
            ),
            WorkflowStep.objects.create(
                workflow=invoice_recon, sequence=3, actor="Finance manager",
                action="Review and approve unmatched exceptions.", system=spreadsheet_system,
                manual_effort_minutes=15, pain_level=2,
            ),
        ]
        pp = PainPoint.objects.create(
            workflow=invoice_recon, step=steps[0], category=PainPointCategory.DUPLICATION,
            description="The matching spreadsheet is duplicated and edited by three analysts in "
            "parallel, causing version conflicts.",
            frequency=4, impact=2, confidence=3,
            evidence="Two version-conflict incidents reported in the last quarter.",
        )
        opp = AutomationOpportunity.objects.create(
            workflow=invoice_recon,
            title="Auto-match invoices to POs on exact reference",
            proposed_solution="Retrieve-and-classify assistant proposes matches for exact PO "
            "reference hits, leaving fuzzy cases for manual review.",
            ai_role=AiRole.RETRIEVE,
            human_in_loop_required=True,
        )
        self.opp_invoice_match = opp
        opp.pain_points.set([pp])

        expense_approval = Workflow.objects.create(
            name="Expense Approval",
            business_unit=finance_bu,
            owner=analyst,
            description="Employee expense claim review and approval.",
            current_state_summary="A manager reviews each expense claim against policy manually.",
            desired_outcome="Faster turnaround on low-risk claims.",
            volume_per_month=400,
            frequency="daily",
            criticality="low",
            status=WorkflowStatus.DISCOVERY,
        )
        WorkflowStep.objects.create(
            workflow=expense_approval, sequence=1, actor="Manager",
            action="Review expense claim against policy limits.", manual_effort_minutes=4,
            pain_level=1,
        )

    # ------------------------------------------------------------------
    # Motor Underwriting — sketched thinner
    # ------------------------------------------------------------------
    def _seed_motor_underwriting(self, analyst):
        motor_bu, _ = BusinessUnit.objects.get_or_create(
            name="Motor Underwriting", defaults={"description": "Motor policy pricing and risk acceptance."}
        )
        core_system, _ = System.objects.get_or_create(
            name="RiskEngine",
            defaults={"system_type": SystemType.CORE, "description": "Underwriting rating engine."},
        )

        quoting = Workflow.objects.create(
            name="New Policy Quoting",
            business_unit=motor_bu,
            owner=analyst,
            description="Generating a motor insurance quote for a new applicant.",
            current_state_summary="An underwriter reviews referred quotes that fall outside "
            "automated rating rules.",
            desired_outcome="Fewer manual referrals for borderline-but-safe risks.",
            volume_per_month=2000,
            frequency="continuous",
            criticality="high",
            status=WorkflowStatus.DISCOVERY,
        )
        self.workflow_quoting = quoting
        steps = [
            WorkflowStep.objects.create(
                workflow=quoting, sequence=1, actor="Underwriter",
                action="Review referred quote against underwriting guidelines.",
                system=core_system, manual_effort_minutes=10, pain_level=2, risk_level=3,
            ),
            WorkflowStep.objects.create(
                workflow=quoting, sequence=2, actor="Underwriter",
                action="Decide accept, decline, or refer to senior underwriter.",
                system=core_system, manual_effort_minutes=5, risk_level=4,
            ),
        ]
        Control.objects.create(
            step=steps[1], control_type=ControlType.APPROVAL,
            description="Declines require senior underwriter countersignature.",
            owner="Senior underwriter",
        )
        PainPoint.objects.create(
            workflow=quoting, step=steps[0], category=PainPointCategory.REPORTING,
            description="No summary view of why a quote was referred; underwriters re-derive "
            "the referral reason from raw rating engine output.",
            frequency=3, impact=2, confidence=2,
            evidence="Underwriter feedback in Q2 retro.",
        )

        renewal = Workflow.objects.create(
            name="Renewal Risk Review",
            business_unit=motor_bu,
            owner=analyst,
            description="Reviewing renewing policies for material risk changes.",
            current_state_summary="An underwriter samples renewals for manual review.",
            desired_outcome="Risk-based sampling instead of a flat percentage.",
            volume_per_month=1500,
            frequency="monthly",
            criticality="medium",
            status=WorkflowStatus.DISCOVERY,
        )
        WorkflowStep.objects.create(
            workflow=renewal, sequence=1, actor="Underwriter",
            action="Sample renewals and check for material risk changes.",
            manual_effort_minutes=8, pain_level=1,
        )
