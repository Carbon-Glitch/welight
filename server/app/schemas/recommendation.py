from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class SurfaceBehaviorSnapshot(BaseModel):
    pattern: str = ""
    evidence: str = ""


class AttachmentStyleSnapshot(BaseModel):
    type: str = ""
    confidence: str = ""


class CoreNeedSnapshot(BaseModel):
    need: str
    depth: str = ""
    evidence: str = ""


class EmotionalGapSnapshot(BaseModel):
    gap: str = ""
    filler: str = ""
    urgency: str = ""


class RelationshipPatternSnapshot(BaseModel):
    preferred: str = ""
    avoided: str = ""


class DefenseMechanismSnapshot(BaseModel):
    primary: str = ""
    triggers: str = ""
    workaround: str = ""


class VulnerabilityPointsSnapshot(BaseModel):
    sensitivities: list[str] = Field(default_factory=list)
    landmines: list[str] = Field(default_factory=list)


class RecommendedApproachSnapshot(BaseModel):
    precision_match: str = ""
    surprise_opportunity: str = ""


class UserProfileInference(BaseModel):
    surface_behavior: SurfaceBehaviorSnapshot = Field(default_factory=SurfaceBehaviorSnapshot)
    attachment_style: AttachmentStyleSnapshot = Field(default_factory=AttachmentStyleSnapshot)
    core_needs: list[CoreNeedSnapshot] = Field(default_factory=list)
    emotional_gap: EmotionalGapSnapshot = Field(default_factory=EmotionalGapSnapshot)
    relationship_pattern: RelationshipPatternSnapshot = Field(default_factory=RelationshipPatternSnapshot)
    defense_mechanisms: DefenseMechanismSnapshot = Field(default_factory=DefenseMechanismSnapshot)
    vulnerability_points: VulnerabilityPointsSnapshot = Field(default_factory=VulnerabilityPointsSnapshot)
    recommended_approach: RecommendedApproachSnapshot = Field(default_factory=RecommendedApproachSnapshot)


class RecommendationDecision(BaseModel):
    recommendation_type: Literal["existing", "new"] = "existing"
    npc_id: str = ""
    match_reason: str = ""
    surprise_element: str = ""
    new_npc: Optional[dict] = None


class RecommendationResult(BaseModel):
    strategy: Literal["precision", "surprise"]
    source: str
    user_profile: UserProfileInference
    decision: RecommendationDecision
