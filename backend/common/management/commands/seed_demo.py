"""Synthetic demo workspace: 3 business units, ~6 workflows. Claims/FNOL is built
out deeply; Finance and Motor Underwriting are sketched thinner (Phase 0 brief §5).

All data here is synthetic — no real names, no real claim data.
"""

from django.contrib.auth import get_user_model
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
from patterns.models import PatternPolarity, ReusablePattern
from prototypes.models import AgentPrototype, PromptVersion, TestCase

User = get_user_model()

SEEDED_PATTERNS = [
    dict(
        name="Draft-then-review for customer-facing text",
        polarity=PatternPolarity.PATTERN,
        description="The assistant drafts customer-facing copy (acknowledgement emails, "
        "coverage summaries); a human edits and sends. The AI never has send access.",
        when_to_use="Any customer-facing communication step with legal or reputational exposure.",
        risks="Reviewer fatigue can degrade into rubber-stamping if volume is high.",
    ),
    dict(
        name="Structured extraction before automating a decision",
        polarity=PatternPolarity.PATTERN,
        description="Automate the extraction/classification step first (structuring free-text "
        "input) and leave the downstream decision manual until the extraction is proven.",
        when_to_use="Workflows where the input is unstructured (emails, PDFs, free-text notes).",
        risks="Extraction errors compound silently if nobody audits a sample.",
    ),
    dict(
        name="Anchor context over open-ended retrieval",
        polarity=PatternPolarity.BEST_PRACTICE,
        description="Pre-stuff the current object's context deterministically rather than "
        "letting the model freely search; keep search as an escape hatch, not the default path.",
        when_to_use="Any grounded-chat feature where the 'current object' is already known.",
        risks="None significant if token budgets are respected; silent truncation is the failure mode.",
    ),
    dict(
        name="Human floor on residual risk",
        polarity=PatternPolarity.BEST_PRACTICE,
        description="Human-in-the-loop reduces a risk score, but never below a floor — "
        "'add a human' should narrow risk, not launder it away entirely.",
        when_to_use="Any risk-scoring rubric where human review is a mitigating input.",
        risks="Floor value itself is a judgement call and should be revisited with real incidents.",
    ),
    dict(
        name="Automating around a broken source system",
        polarity=PatternPolarity.ANTI_PATTERN,
        description="Building an AI layer to compensate for a system nobody wants to fix, "
        "instead of fixing or replacing the data source. The automation inherits the rot.",
        when_to_use="Red flag when a proposed solution's main value is 'coping with System X'.",
        risks="Locks in the broken system for longer because the pain becomes invisible.",
    ),
    dict(
        name="Scoring without evidence",
        polarity=PatternPolarity.ANTI_PATTERN,
        description="Producing a confident numeric score (value, risk, readiness) when the "
        "underlying inputs were never actually assessed — defaults masquerading as judgement.",
        when_to_use="Red flag whenever a score field claims a value nobody entered.",
        risks="Erodes trust in the whole scoring system once one fabricated number is found.",
    ),
]


class Command(BaseCommand):
    help = "Seed a synthetic demo workspace: business units, workflows, opportunities, patterns."

    @transaction.atomic
    def handle(self, *args, **options):
        analyst = self._seed_user()
        self._seed_patterns()
        self._seed_claims(analyst)
        self._seed_finance(analyst)
        self._seed_motor_underwriting(analyst)
        self.stdout.write(self.style.SUCCESS("Seed complete."))

    def _seed_user(self):
        user, _ = User.objects.get_or_create(
            username="demo.analyst", defaults={"email": "demo.analyst@example.com"}
        )
        return user

    def _seed_patterns(self):
        for data in SEEDED_PATTERNS:
            ReusablePattern.objects.get_or_create(name=data["name"], defaults={**data, "is_seeded": True})
        self.stdout.write(f"  seeded {len(SEEDED_PATTERNS)} reusable patterns")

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
