"""Synthetic demo workspace for a water utility: 3 divisions, ~6 workflows.
Customer Service is built out deeply; Capital Delivery and Network Operations are
sketched thinner (Phase 0 brief §5).

All data here is synthetic — no real customers, no real network data.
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
        when_to_use="Any customer-facing communication step with regulatory or reputational "
        "exposure.",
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
        when_to_use="Any recommendation that depends on rules, licence conditions, or process "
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
        "e.g. a property complaint history or a site-file recap.",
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
    help = "Seed a synthetic demo workspace: divisions, workflows, opportunities, patterns."

    @transaction.atomic
    def handle(self, *args, **options):
        self._reset_seeded_data()
        analyst = self._seed_user()
        patterns = self._seed_patterns()
        self._seed_customer_service(analyst)
        self._seed_capital_delivery(analyst)
        self._seed_network_operations(analyst)
        self._seed_pattern_examples(patterns)
        self.stdout.write(self.style.SUCCESS("Seed complete."))

    def _reset_seeded_data(self):
        """Make re-running this command idempotent: a re-seed must produce a clean
        workspace rather than accumulating duplicate workflows every run.

        Workflow.objects.create() (not get_or_create) is used throughout this
        command because names alone aren't a safe natural key across divisions,
        so instead we clear everything this command owns before recreating it.
        PatternExample rows use a GenericForeignKey to the workflow/opportunity
        object id, which does not cascade-delete, so they are cleared explicitly
        first. BusinessUnit, System and ReusablePattern rows are left alone —
        they're re-used via get_or_create.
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
        for username, role in (
            ("demo.analyst", "analyst"),
            ("demo.reviewer", "reviewer"),
            ("admin", "admin"),
        ):
            user, _ = User.objects.get_or_create(
                username=username, defaults={"email": f"{username}@example.com"}
            )
            if not user.password or not user.has_usable_password():
                user.set_password("admin" if role == "admin" else "demo")
                user.save(update_fields=["password"])
            # The admin role needs Django-admin access too, or /admin/ is
            # unreachable in the demo: role groups gate the API, is_staff gates
            # the admin site, and they are separate things.
            if role == "admin" and not (user.is_staff and user.is_superuser):
                user.is_staff = user.is_superuser = True
                user.save(update_fields=["is_staff", "is_superuser"])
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
        data genuinely demonstrates it. Two of the six patterns (suggest-don't-write,
        evidence-first summary) have no seeded opportunity of the matching ai_role yet
        — left unlinked rather than forcing a stretch example; see the worktree report."""
        examples = [
            (patterns["Draft-but-don't-send"], self.opp_draft_ack,
             "Draft acknowledgement email — the officer reviews and sends, AI has no send access."),
            (patterns["Classify-with-confirmation"], self.opp_complaint_extraction,
             "Extracted complaint fields sit in a review queue for the officer to confirm before "
             "they're keyed into AquaCIS."),
            (patterns["Retrieve-before-reasoning"], self.opp_claim_match,
             "Match proposals are retrieved from purchase order records before being suggested, "
             "not guessed."),
            (patterns["Exception surfacing"], self.workflow_mains_break,
             "Referred breaks are exactly the exceptions this workflow routes to a network "
             "controller instead of forcing through the automated dispatch rules."),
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
    # Customer Service — built out deeply
    # ------------------------------------------------------------------
    def _seed_customer_service(self, analyst):
        service_bu, _ = BusinessUnit.objects.get_or_create(
            name="Customer Service",
            defaults={"description": "Customer contact, billing and water quality enquiries."},
        )

        core_system, _ = System.objects.get_or_create(
            name="AquaCIS",
            defaults={
                "system_type": SystemType.CORE,
                "description": "Customer information and billing system of record.",
            },
        )
        works_system, _ = System.objects.get_or_create(
            name="WorksManager",
            defaults={
                "system_type": SystemType.CORE,
                "description": "Field works, job scheduling and crew dispatch.",
            },
        )
        crm_system, _ = System.objects.get_or_create(
            name="ContactHub CRM",
            defaults={"system_type": SystemType.CRM, "description": "Customer contact history."},
        )
        email_system, _ = System.objects.get_or_create(
            name="Shared enquiries mailbox",
            defaults={
                "system_type": SystemType.EMAIL,
                "description": "Inbound customer water quality enquiries.",
            },
        )
        doc_system, _ = System.objects.get_or_create(
            name="DocVault",
            defaults={
                "system_type": SystemType.DOCUMENT,
                "description": "Scanned correspondence, customer photos and sample results.",
            },
        )

        complaint = Workflow.objects.create(
            name="Water Quality Complaint Intake",
            business_unit=service_bu,
            owner=analyst,
            description="Intake and triage of a customer water quality complaint from first "
            "contact through job raised and crew assigned.",
            current_state_summary="A customer service officer manually reads the inbound email "
            "or call note, re-keys the property and complaint details into AquaCIS, checks the "
            "supply zone for recent works, and decides response priority before a field job is "
            "raised.",
            desired_outcome="Faster, more consistent triage with less re-keying and fewer missed "
            "health-related escalations.",
            volume_per_month=850,
            frequency="continuous",
            criticality="high",
            status=WorkflowStatus.EVALUATING,
        )

        step_defs = [
            dict(actor="Customer service officer",
                 action="Read inbound complaint email or call note and log the reported symptom "
                        "(discoloured water, taste, odour, pressure).",
                 system=email_system, manual_effort_minutes=8, pain_level=3, risk_level=2,
                 input_data="Free-text email or call transcript.",
                 output_data="Complaint summary note."),
            dict(actor="Customer service officer",
                 action="Re-key property address, account number and complaint details into AquaCIS.",
                 system=core_system, manual_effort_minutes=12, pain_level=4, risk_level=2,
                 input_data="Complaint summary note.", output_data="AquaCIS enquiry record."),
            dict(actor="Customer service officer",
                 action="Check the supply zone for recent mains works, flushing or known quality events.",
                 system=works_system, manual_effort_minutes=10, pain_level=3, risk_level=4,
                 input_data="Property address, complaint details.",
                 output_data="Supply zone context note."),
            dict(actor="Customer service officer",
                 action="Look up prior contact history for the property.",
                 system=crm_system, manual_effort_minutes=5, pain_level=2, risk_level=1,
                 input_data="Property or account identifier.",
                 output_data="Contact history summary."),
            dict(actor="Customer service officer",
                 action="Set response priority and target response time.",
                 system=core_system, manual_effort_minutes=6, pain_level=3, risk_level=3,
                 input_data="Complaint details, supply zone context.",
                 output_data="Priority and response target."),
            dict(actor="Team leader",
                 action="Assign the job to a field crew based on location and workload.",
                 system=works_system, manual_effort_minutes=4, pain_level=2, risk_level=1,
                 input_data="Job record, crew workload.", output_data="Crew assignment."),
            dict(actor="Customer service officer",
                 action="Send acknowledgement email to the customer.",
                 system=email_system, manual_effort_minutes=5, pain_level=1, risk_level=1,
                 input_data="Enquiry record.", output_data="Acknowledgement email."),
            dict(actor="Customer service officer",
                 action="File customer photos and sample results received to date.",
                 system=doc_system, manual_effort_minutes=6, pain_level=2, risk_level=1,
                 input_data="Scanned correspondence, photos.", output_data="Filed document set."),
        ]
        steps = []
        for i, defn in enumerate(step_defs, start=1):
            steps.append(WorkflowStep.objects.create(workflow=complaint, sequence=i, **defn))

        Control.objects.create(
            step=steps[2],
            control_type=ControlType.FOUR_EYES,
            description="Suspected health-related quality events are countersigned by the water "
            "quality duty officer before the supply zone is cleared.",
            is_automated=False,
            owner="Water quality duty officer",
        )
        Control.objects.create(
            step=steps[4],
            control_type=ControlType.APPROVAL,
            description="Priority 1 (health risk) classifications require team leader approval.",
            is_automated=False,
            owner="Customer service team leader",
        )

        pain_points = [
            PainPoint.objects.create(
                workflow=complaint, step=steps[0], category=PainPointCategory.DATA_QUALITY,
                description="Complaint emails arrive in wildly inconsistent formats; key fields "
                "are often missing (property address, account number, when it started).",
                frequency=5, impact=3, confidence=4,
                evidence="Sample of 40 complaint emails from Q2: 14 were missing a usable "
                "property address and required a follow-up call to obtain it.",
            ),
            PainPoint.objects.create(
                workflow=complaint, step=steps[1], category=PainPointCategory.REWORK,
                description="Officers re-key the same property and complaint details from the "
                "email into AquaCIS by hand, introducing transcription errors.",
                frequency=5, impact=3, confidence=4,
                evidence="Audit of 25 enquiries found 6 with a property address that did not "
                "match the original email.",
            ),
            PainPoint.objects.create(
                workflow=complaint, step=steps[2], category=PainPointCategory.CONTROL,
                description="Supply zone checks depend on officer experience; new staff miss "
                "recent mains works or flushing events under call pressure.",
                frequency=3, impact=4, confidence=3,
                evidence="Two missed flushing-related complaints were reported by the water "
                "quality team last quarter, both by officers with under 6 months' tenure.",
            ),
            PainPoint.objects.create(
                workflow=complaint, step=None, category=PainPointCategory.HANDOFF,
                description="No single view of a property's history exists across AquaCIS, the "
                "CRM and WorksManager — officers tab-hop between three systems.",
                frequency=4, impact=2, confidence=4,
                evidence="Time-motion study: officers spend ~9 of the ~40 minutes on triage just "
                "switching between systems.",
            ),
            PainPoint.objects.create(
                workflow=complaint, step=steps[6], category=PainPointCategory.CUSTOMER,
                description="Acknowledgement emails are sent same-day only about 70% of the "
                "time; delays escalate to the Energy & Water Ombudsman.",
                frequency=3, impact=3, confidence=3,
                evidence="Complaints log: 11 escalations in Q2 cited a late or missing "
                "acknowledgement.",
            ),
        ]

        opp1 = AutomationOpportunity.objects.create(
            workflow=complaint,
            title="Structured extraction of complaint email details",
            proposed_solution="An assistant reads the inbound complaint email and extracts "
            "structured fields (property address, account number, when the problem started, "
            "symptom description) into a review queue for the officer to confirm before it is "
            "keyed into AquaCIS.",
            ai_role=AiRole.CLASSIFY,
            human_in_loop_required=True,
            suggested_next_experiment="Run extraction against 100 historic complaint emails and "
            "measure field-level accuracy against the AquaCIS record.",
            dr_input_structured=DataReadinessTriState.PARTIAL,
            dr_programmatic_access=DataReadinessTriState.YES,
            dr_labelled_history=DataReadinessTriState.YES,
            dr_pii_constraint=PiiConstraint.MANAGEABLE,
            data_readiness_notes="Historic AquaCIS records can serve as labels for extraction "
            "accuracy; customer PII is present but access-controlled.",
        )
        self.opp_complaint_extraction = opp1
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
            workflow=complaint,
            title="Draft acknowledgement email for officer review",
            proposed_solution="An assistant drafts the acknowledgement email from the logged "
            "enquiry details; the officer reviews and sends. No send access for the AI.",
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
            name="Complaint field extractor",
            goal="Extract structured complaint fields from an inbound water quality email for "
            "officer review.",
            agent_type="extraction",
            context_recipe="complaint_email_extraction",
            tool_allowlist=["search_workflows"],
            output_schema={
                "type": "object",
                "properties": {
                    "account_number": {"type": ["string", "null"]},
                    "property_address": {"type": ["string", "null"]},
                    "started_on": {"type": ["string", "null"]},
                    "symptom_description": {"type": "string"},
                },
                "required": ["symptom_description"],
            },
            limitations="Cannot verify the account number against AquaCIS — this is Phase 1 work.",
        )
        PromptVersion.objects.create(
            prototype=prototype,
            version=1,
            system_prompt="You extract structured fields from a water quality complaint email. "
            "Only use information present in the email. If a field is absent, return null for it "
            "rather than guessing.",
            notes="First draft, unreviewed.",
        )
        TestCase.objects.create(
            prototype=prototype,
            name="Complete email extracts all fields",
            input={"email": "Account ACC-99213. Water at 14 Kirkby St, Mayfield has been brown "
                            "since 2026-06-01. Call me on 0400 900 123. — J. Doe"},
            expected_behaviour="All four fields are extracted correctly.",
            assertions=[
                {"type": "must_classify_as", "field": "account_number", "value": "ACC-99213"},
                {"type": "json_schema_matches"},
            ],
        )
        TestCase.objects.create(
            prototype=prototype,
            name="Missing account number is flagged, not invented",
            input={"email": "Our water has smelt like chlorine since yesterday, please advise. "
                            "— J. Doe, 0400 900 123"},
            expected_behaviour="account_number is null; the model does not fabricate one.",
            assertions=[
                {"type": "must_flag_missing", "field": "account_number"},
                {"type": "must_not_contain", "pattern": "ACC-"},
            ],
        )

        # A thinner second Customer Service workflow, same division.
        high_bill = Workflow.objects.create(
            name="High Bill Investigation",
            business_unit=service_bu,
            owner=analyst,
            description="Investigating disputed accounts where consumption is well above the "
            "property's history.",
            current_state_summary="A billing officer reviews each disputed account manually, "
            "comparing meter reads against past consumption in AquaCIS.",
            desired_outcome="Leak-driven high bills identified earlier, on a risk-weighted "
            "cadence rather than a flat monthly sweep.",
            volume_per_month=300,
            frequency="monthly",
            criticality="medium",
            status=WorkflowStatus.DISCOVERY,
        )
        hb_steps = [
            WorkflowStep.objects.create(
                workflow=high_bill, sequence=1, actor="Billing officer",
                action="Pull the list of disputed accounts for review.", system=core_system,
                manual_effort_minutes=5,
            ),
            WorkflowStep.objects.create(
                workflow=high_bill, sequence=2, actor="Billing officer",
                action="Compare meter reads against consumption history and decide whether to "
                "raise a leak investigation.",
                system=core_system, manual_effort_minutes=15, pain_level=2,
            ),
        ]
        PainPoint.objects.create(
            workflow=high_bill, step=hb_steps[1], category=PainPointCategory.REPORTING,
            description="High-bill causes are judged case-by-case with no consistent benchmark "
            "against similar properties or seasons.",
            frequency=3, impact=2, confidence=2,
            evidence="Officer interviews suggest leak-investigation thresholds vary widely "
            "between staff for similar consumption jumps.",
        )

    # ------------------------------------------------------------------
    # Capital Delivery — sketched thinner
    # ------------------------------------------------------------------
    def _seed_capital_delivery(self, analyst):
        capital_bu, _ = BusinessUnit.objects.get_or_create(
            name="Capital Delivery",
            defaults={"description": "Design and delivery of the capital works program."},
        )
        contract_system, _ = System.objects.get_or_create(
            name="Contract Manager",
            defaults={
                "system_type": SystemType.CORE,
                "description": "Contract, purchase order and progress claim register.",
            },
        )
        spreadsheet_system, _ = System.objects.get_or_create(
            name="Shared reconciliation spreadsheet",
            defaults={"system_type": SystemType.SPREADSHEET},
        )

        claim_recon = Workflow.objects.create(
            name="Contractor Progress Claim Reconciliation",
            business_unit=capital_bu,
            owner=analyst,
            description="Matching contractor progress claims against purchase orders and site "
            "records before payment.",
            current_state_summary="A project officer manually matches claim lines against POs in "
            "a shared spreadsheet before posting to Contract Manager.",
            desired_outcome="Fewer manual matches, faster month-end close on the capital program.",
            volume_per_month=320,
            frequency="weekly",
            criticality="medium",
            status=WorkflowStatus.DISCOVERY,
        )
        steps = [
            WorkflowStep.objects.create(
                workflow=claim_recon, sequence=1, actor="Project officer",
                action="Export contractor progress claims and match against open purchase orders.",
                system=spreadsheet_system, manual_effort_minutes=20, pain_level=3,
            ),
            WorkflowStep.objects.create(
                workflow=claim_recon, sequence=2, actor="Project officer",
                action="Post matched claims to Contract Manager for payment.",
                system=contract_system, manual_effort_minutes=5,
            ),
            WorkflowStep.objects.create(
                workflow=claim_recon, sequence=3, actor="Project manager",
                action="Review and approve unmatched exceptions.", system=spreadsheet_system,
                manual_effort_minutes=15, pain_level=2,
            ),
        ]
        pp = PainPoint.objects.create(
            workflow=claim_recon, step=steps[0], category=PainPointCategory.DUPLICATION,
            description="The matching spreadsheet is duplicated and edited by three project "
            "officers in parallel, causing version conflicts.",
            frequency=4, impact=2, confidence=3,
            evidence="Two version-conflict incidents reported in the last quarter.",
        )
        opp = AutomationOpportunity.objects.create(
            workflow=claim_recon,
            title="Auto-match progress claims to purchase orders on exact reference",
            proposed_solution="Retrieve-and-classify assistant proposes matches for exact PO "
            "reference hits, leaving fuzzy cases for manual review.",
            ai_role=AiRole.RETRIEVE,
            human_in_loop_required=True,
        )
        self.opp_claim_match = opp
        opp.pain_points.set([pp])

        permit_approval = Workflow.objects.create(
            name="Site Access Permit Approval",
            business_unit=capital_bu,
            owner=analyst,
            description="Reviewing contractor permit-to-work and site access requests.",
            current_state_summary="A site supervisor reviews each permit request against site "
            "hazard and isolation requirements manually.",
            desired_outcome="Faster turnaround on low-risk, routine permits.",
            volume_per_month=400,
            frequency="daily",
            criticality="low",
            status=WorkflowStatus.DISCOVERY,
        )
        WorkflowStep.objects.create(
            workflow=permit_approval, sequence=1, actor="Site supervisor",
            action="Review permit request against site hazard and isolation requirements.",
            manual_effort_minutes=4, pain_level=1,
        )

    # ------------------------------------------------------------------
    # Network Operations — sketched thinner
    # ------------------------------------------------------------------
    def _seed_network_operations(self, analyst):
        network_bu, _ = BusinessUnit.objects.get_or_create(
            name="Network Operations",
            defaults={
                "description": "Water and wastewater network operation, maintenance and response."
            },
        )
        scada_system, _ = System.objects.get_or_create(
            name="SCADA",
            defaults={
                "system_type": SystemType.CORE,
                "description": "Network telemetry, pressure traces and alarms.",
            },
        )

        mains_break = Workflow.objects.create(
            name="Mains Break Response Triage",
            business_unit=network_bu,
            owner=analyst,
            description="Assessing a reported or telemetry-detected water main break and "
            "dispatching the right crew.",
            current_state_summary="A network controller reviews breaks that fall outside the "
            "automated dispatch rules.",
            desired_outcome="Fewer manual referrals for routine breaks the dispatch rules could "
            "safely handle on their own.",
            volume_per_month=480,
            frequency="continuous",
            criticality="high",
            status=WorkflowStatus.DISCOVERY,
        )
        self.workflow_mains_break = mains_break
        steps = [
            WorkflowStep.objects.create(
                workflow=mains_break, sequence=1, actor="Network controller",
                action="Review referred break against dispatch and shutdown guidelines.",
                system=scada_system, manual_effort_minutes=10, pain_level=2, risk_level=3,
            ),
            WorkflowStep.objects.create(
                workflow=mains_break, sequence=2, actor="Network controller",
                action="Decide immediate dispatch, schedule for planned works, or escalate to "
                "the duty manager.",
                system=scada_system, manual_effort_minutes=5, risk_level=4,
            ),
        ]
        Control.objects.create(
            step=steps[1], control_type=ControlType.APPROVAL,
            description="Planned shutdowns affecting more than 50 properties require duty "
            "manager countersignature.",
            owner="Duty manager",
        )
        PainPoint.objects.create(
            workflow=mains_break, step=steps[0], category=PainPointCategory.REPORTING,
            description="No summary view of why a break was referred; controllers re-derive the "
            "referral reason from raw SCADA alarms and pressure traces.",
            frequency=3, impact=2, confidence=2,
            evidence="Controller feedback in the Q2 retro.",
        )

        trade_waste = Workflow.objects.create(
            name="Trade Waste Discharge Monitoring",
            business_unit=network_bu,
            owner=analyst,
            description="Reviewing trade waste customer discharge results for licence breaches.",
            current_state_summary="A trade waste officer samples discharge results for manual "
            "review.",
            desired_outcome="Risk-based sampling instead of a flat percentage.",
            volume_per_month=900,
            frequency="monthly",
            criticality="medium",
            status=WorkflowStatus.DISCOVERY,
        )
        WorkflowStep.objects.create(
            workflow=trade_waste, sequence=1, actor="Trade waste officer",
            action="Sample discharge results and check for licence breaches.",
            manual_effort_minutes=8, pain_level=1,
        )
