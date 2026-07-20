from __future__ import annotations

from backend.app.schemas.core import (
    ActionType,
    ContentForm,
    DecisionContext,
    DecisionOutcome,
    EgressLevel,
    Envelope,
    LogMode,
    PolicyDecision,
    PrivacyLevel,
)


class PolicyEngine:
    def __init__(self, policy_version: str = "v3.0") -> None:
        self.policy_version = policy_version
        self._egress_matrix = {
            PrivacyLevel.PUBLIC: {
                EgressLevel.LOCAL_ONLY: ContentForm.FULL,
                EgressLevel.LOCAL_PREFERRED: ContentForm.FULL,
                EgressLevel.NETWORK_READ: ContentForm.FULL,
                EgressLevel.CLOUD_INFERENCE: ContentForm.FULL,
                EgressLevel.EXTERNAL_SYNC: ContentForm.FULL,
            },
            PrivacyLevel.SHAREABLE: {
                EgressLevel.LOCAL_ONLY: ContentForm.FULL,
                EgressLevel.LOCAL_PREFERRED: ContentForm.FULL,
                EgressLevel.NETWORK_READ: ContentForm.SUMMARY,
                EgressLevel.CLOUD_INFERENCE: ContentForm.SUMMARY,
                EgressLevel.EXTERNAL_SYNC: ContentForm.SUMMARY,
            },
            PrivacyLevel.LOCAL_PRIVATE: {
                EgressLevel.LOCAL_ONLY: ContentForm.FULL,
                EgressLevel.LOCAL_PREFERRED: ContentForm.FULL,
                EgressLevel.NETWORK_READ: ContentForm.NONE,
                EgressLevel.CLOUD_INFERENCE: ContentForm.NONE,
                EgressLevel.EXTERNAL_SYNC: ContentForm.NONE,
            },
            PrivacyLevel.STRICT_PRIVATE: {
                EgressLevel.LOCAL_ONLY: ContentForm.FULL,
                EgressLevel.LOCAL_PREFERRED: ContentForm.FULL,
                EgressLevel.NETWORK_READ: ContentForm.NONE,
                EgressLevel.CLOUD_INFERENCE: ContentForm.NONE,
                EgressLevel.EXTERNAL_SYNC: ContentForm.NONE,
            },
            PrivacyLevel.SECRET_CREDENTIAL: {
                EgressLevel.LOCAL_ONLY: ContentForm.NONE,
                EgressLevel.LOCAL_PREFERRED: ContentForm.NONE,
                EgressLevel.NETWORK_READ: ContentForm.NONE,
                EgressLevel.CLOUD_INFERENCE: ContentForm.NONE,
                EgressLevel.EXTERNAL_SYNC: ContentForm.NONE,
            },
        }

    def decide(self, action: ActionType, envelope: Envelope, ctx: DecisionContext) -> PolicyDecision:
        if envelope.hash is None:
            envelope.ensure_hash()

        if action == ActionType.LOG_WRITE:
            return self._decide_log_write(action, envelope)

        if action == ActionType.EGRESS_SEND:
            return self._decide_egress(action, envelope, ctx)

        if action == ActionType.CONTEXT_INJECT:
            return self._decide_context_inject(action, envelope, ctx)

        if action == ActionType.MEMORY_WRITE:
            return self._decide_memory_write(action, envelope, ctx)

        if action == ActionType.TOOL_CALL:
            return self._decide_tool_call(action, envelope, ctx)

        return PolicyDecision(
            action=action,
            outcome=DecisionOutcome.DENY,
            allowed_form=ContentForm.NONE,
            rule_id="deny.unknown_action",
            reasons=["Unknown action."],
            evidence=[f"envelope_hash={envelope.hash}"],
            policy_version=self.policy_version,
        )

    def _decide_log_write(self, action: ActionType, envelope: Envelope) -> PolicyDecision:
        mode = envelope.governance.allow_logging
        if mode == LogMode.NONE:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.DENY,
                allowed_form=ContentForm.NONE,
                rule_id="log.none",
                reasons=["Logging disabled for this envelope."],
                evidence=[f"privacy={envelope.governance.privacy_level.value}"],
                policy_version=self.policy_version,
            )

        if mode == LogMode.SUMMARY_ONLY:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.ALLOW_WITH_TRANSFORM,
                allowed_form=ContentForm.SUMMARY,
                rule_id="log.summary_only",
                reasons=["Only summary logging is allowed."],
                evidence=[f"privacy={envelope.governance.privacy_level.value}"],
                policy_version=self.policy_version,
            )

        return PolicyDecision(
            action=action,
            outcome=DecisionOutcome.ALLOW_WITH_TRANSFORM,
            allowed_form=ContentForm.REDACTED,
            rule_id="log.redacted",
            reasons=["Redacted logging is allowed."],
            evidence=[f"privacy={envelope.governance.privacy_level.value}"],
            policy_version=self.policy_version,
        )

    def _decide_egress(self, action: ActionType, envelope: Envelope, ctx: DecisionContext) -> PolicyDecision:
        destination = ctx.destination_egress
        privacy = envelope.governance.privacy_level
        max_form = self._egress_matrix[privacy][destination]

        if max_form == ContentForm.NONE:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.DENY,
                allowed_form=ContentForm.NONE,
                rule_id="egress.denied_by_matrix",
                reasons=["This privacy level cannot leave the machine for this destination."],
                evidence=[
                    f"privacy={privacy.value}",
                    f"destination={destination.value}",
                    f"envelope_hash={envelope.hash}",
                ],
                policy_version=self.policy_version,
            )

        outcome = DecisionOutcome.ALLOW if max_form == ContentForm.FULL else DecisionOutcome.ALLOW_WITH_TRANSFORM
        rule_id = "egress.allow_full" if max_form == ContentForm.FULL else "egress.allow_transform"

        return PolicyDecision(
            action=action,
            outcome=outcome,
            allowed_form=max_form,
            rule_id=rule_id,
            reasons=["Egress allowed under policy matrix."],
            evidence=[
                f"privacy={privacy.value}",
                f"destination={destination.value}",
                f"egress_cap={envelope.governance.egress_cap.value}",
            ],
            policy_version=self.policy_version,
        )

    def _decide_context_inject(self, action: ActionType, envelope: Envelope, ctx: DecisionContext) -> PolicyDecision:
        if ctx.destination_egress in {
            EgressLevel.NETWORK_READ,
            EgressLevel.CLOUD_INFERENCE,
            EgressLevel.EXTERNAL_SYNC,
        }:
            return self._decide_egress(ActionType.EGRESS_SEND, envelope, ctx)

        if envelope.governance.privacy_level == PrivacyLevel.SECRET_CREDENTIAL:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.DENY,
                allowed_form=ContentForm.NONE,
                rule_id="context.secret_never_inject",
                reasons=["Secrets must not enter model context."],
                evidence=[f"envelope_hash={envelope.hash}"],
                policy_version=self.policy_version,
            )

        return PolicyDecision(
            action=action,
            outcome=DecisionOutcome.ALLOW,
            allowed_form=ContentForm.FULL,
            rule_id="context.local_inject_ok",
            reasons=["Local-only context injection is allowed."],
            evidence=[
                f"privacy={envelope.governance.privacy_level.value}",
                f"destination={ctx.destination_egress.value}",
            ],
            policy_version=self.policy_version,
        )

    def _decide_memory_write(self, action: ActionType, envelope: Envelope, ctx: DecisionContext) -> PolicyDecision:
        privacy = envelope.governance.privacy_level

        if privacy == PrivacyLevel.SECRET_CREDENTIAL:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.DENY,
                allowed_form=ContentForm.NONE,
                rule_id="memory.secret_store_required",
                reasons=["Secrets must go to a dedicated secret store, not normal memory."],
                evidence=[f"envelope_hash={envelope.hash}"],
                policy_version=self.policy_version,
            )

        if ctx.explicit_user_intent:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.ALLOW,
                allowed_form=ContentForm.FULL,
                rule_id="memory.explicit_user_write",
                reasons=["User explicitly requested memory write."],
                evidence=[f"privacy={privacy.value}"],
                policy_version=self.policy_version,
            )

        if ctx.allow_automatic_low_risk and privacy in {PrivacyLevel.PUBLIC, PrivacyLevel.SHAREABLE}:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.ALLOW,
                allowed_form=ContentForm.FULL,
                rule_id="memory.auto_low_risk",
                reasons=["Low-risk automatic memory write is allowed."],
                evidence=[f"privacy={privacy.value}"],
                policy_version=self.policy_version,
            )

        return PolicyDecision(
            action=action,
            outcome=DecisionOutcome.DENY,
            allowed_form=ContentForm.NONE,
            rule_id="memory.no_auto_write",
            reasons=["Automatic memory write is denied for this content."],
            evidence=[f"privacy={privacy.value}"],
            policy_version=self.policy_version,
        )

    def _decide_tool_call(self, action: ActionType, envelope: Envelope, ctx: DecisionContext) -> PolicyDecision:
        tool_tier = int(ctx.meta.get("tool_tier", 0))
        user_approved = bool(ctx.meta.get("user_approved", False))
        sandboxed = bool(ctx.meta.get("sandboxed", False))
        network = bool(ctx.meta.get("network", False))

        if envelope.governance.privacy_level == PrivacyLevel.SECRET_CREDENTIAL:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.DENY,
                allowed_form=ContentForm.NONE,
                rule_id="tool.secret_block",
                reasons=["Secrets cannot be passed into general tool execution."],
                evidence=[f"tool_tier={tool_tier}"],
                policy_version=self.policy_version,
            )

        if network:
            egress_decision = self._decide_egress(ActionType.EGRESS_SEND, envelope, ctx)
            if egress_decision.outcome == DecisionOutcome.DENY:
                return PolicyDecision(
                    action=action,
                    outcome=DecisionOutcome.DENY,
                    allowed_form=ContentForm.NONE,
                    rule_id="tool.network_denied_by_egress",
                    reasons=["Network tool call denied by egress policy."],
                    evidence=egress_decision.evidence,
                    policy_version=self.policy_version,
                )

        if tool_tier <= 1:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.ALLOW,
                allowed_form=ContentForm.FULL,
                rule_id="tool.low_tier_ok",
                reasons=["Low-tier tool call allowed."],
                evidence=[f"tool_tier={tool_tier}"],
                policy_version=self.policy_version,
            )

        if tool_tier == 2 and user_approved:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.ALLOW,
                allowed_form=ContentForm.FULL,
                rule_id="tool.local_write_approved",
                reasons=["Tier-2 tool allowed after explicit approval."],
                evidence=[f"tool_tier={tool_tier}"],
                policy_version=self.policy_version,
            )

        if tool_tier >= 3 and user_approved and sandboxed:
            return PolicyDecision(
                action=action,
                outcome=DecisionOutcome.ALLOW,
                allowed_form=ContentForm.FULL,
                rule_id="tool.exec_sandboxed_approved",
                reasons=["High-risk tool allowed only with approval and sandbox."],
                evidence=[f"tool_tier={tool_tier}", f"sandboxed={sandboxed}"],
                policy_version=self.policy_version,
            )

        return PolicyDecision(
            action=action,
            outcome=DecisionOutcome.DENY,
            allowed_form=ContentForm.NONE,
            rule_id="tool.approval_required",
            reasons=["Tool call requires stronger approval or sandboxing."],
            evidence=[f"tool_tier={tool_tier}", f"user_approved={user_approved}", f"sandboxed={sandboxed}"],
            policy_version=self.policy_version,
        )