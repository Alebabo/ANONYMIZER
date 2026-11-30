"""End-to-end protection: detect -> classify -> policy -> anonymize.

This is the single entry point used by /v1/protect, documents, MCP and the playground. The anonymized text is
only returned when the policy allows sending it to the requested
destination; otherwise ``text`` is ``None`` and the caller must not forward
anything.
"""

from __future__ import annotations

from pydantic import BaseModel

from anonymizer.anonymize import AnonymizationResult, AnonymizerConfig, LeakError, OpenAnonymizer
from anonymizer.classify import Classifier, DocumentClassification
from anonymizer.detect import Detector
from anonymizer.policy import Policy, PolicyDecision, PolicyEngine, builtin_policy
from anonymizer.vault import Vault


class ProtectResult(BaseModel):
    text: str | None                          # safe to send; None if not allowed or dry run
    preview_text: str | None = None           # preview only (never to send): gated text, gate entities redacted
    preview_leaks: list[str] = []             # entity types whose original value is still in preview_text
    leak_held: bool = False                   # policy allowed it, but the strict leak check stopped the text
    decision: PolicyDecision
    classification: DocumentClassification
    anonymization: AnonymizationResult | None

    @property
    def allowed(self) -> bool:
        return self.decision.may_send and not self.leak_held


class Pipeline:
    def __init__(
        self,
        policy: Policy | None = None,
        detector: Detector | None = None,
        classifier: Classifier | None = None,
        anonymizer_config: AnonymizerConfig | None = None,
        vault: Vault | None = None,
    ) -> None:
        self.policy = policy or builtin_policy()
        self.detector = detector or Detector()
        self.classifier = classifier or Classifier()
        self.anonymizer = OpenAnonymizer(anonymizer_config, vault=vault)

    def protect(
        self,
        text: str,
        destination: str = "external",
        namespace: str | None = None,
        language: str | None = None,
        dry_run: bool = False,
        preview: bool = False,
    ) -> ProtectResult:
        return self.protect_scan(text, self.detector.scan(text, language), destination, namespace, dry_run, preview)

    def protect_scan(
        self,
        text: str,
        scan,
        destination: str = "external",
        namespace: str | None = None,
        dry_run: bool = False,
        preview: bool = False,
    ) -> ProtectResult:
        """Like :meth:`protect` with a precomputed (e.g. document-degraded) scan.

        ``preview``: when the policy does not allow sending, still anonymize into ``preview_text`` (gate actions
        map to redact, see ``ACTION_TO_METHOD``). For a person looking at the result, never for sending."""
        classification = self.classifier.classify_text(text, scan)
        decision = PolicyEngine(self.policy).evaluate(scan.detections, classification, destination, dry_run)
        anonymization, leak_held = None, False
        # A dry run only reports the decision: no text, no vault entries.
        if decision.may_send and not dry_run:
            # Strict leak check raises before anything can be returned. With preview, the person sees why instead.
            try:
                anonymization = self.anonymizer.anonymize(text, scan, plan=decision.plan, namespace=namespace)
            except LeakError:
                if not preview:
                    raise
                leak_held = True
        preview_text, preview_leaks = None, []
        if preview and not dry_run and anonymization is None:
            # Display only, to the person who typed the text: not strict, leaked values are reported instead.
            lenient = OpenAnonymizer(self.anonymizer.config.model_copy(update={"strict": False}), vault=self.anonymizer.vault)
            shown = lenient.anonymize(text, scan, plan=decision.plan, namespace=namespace)
            types = {t.detection_id: t.entity_type for t in shown.transformations}
            preview_text, preview_leaks = shown.text, sorted({types.get(i, "unknown") for i in shown.leaks})
        return ProtectResult(
            text=anonymization.text if anonymization else None, preview_text=preview_text, preview_leaks=preview_leaks, leak_held=leak_held,
            decision=decision, classification=classification, anonymization=anonymization,
        )
