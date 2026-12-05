from __future__ import annotations

from enum import StrEnum


class Phase(StrEnum):
    LOBBY = "LOBBY"
    PRESENTING = "PRESENTING"
    THINK = "THINK"
    SCAN = "SCAN"
    DIALOGUE = "DIALOGUE"
    REVISE = "REVISE"
    CURATE = "CURATE"
    DISCUSSION_READY = "DISCUSSION_READY"
    DISCUSSION = "DISCUSSION"
    ENDED = "ENDED"


ROUND_PHASES = {Phase.THINK, Phase.SCAN, Phase.DIALOGUE, Phase.REVISE, Phase.CURATE}
TIMED_PHASES = {Phase.THINK, Phase.SCAN, Phase.DIALOGUE, Phase.REVISE, Phase.CURATE}
SLIDE_PHASES = {Phase.PRESENTING, Phase.DISCUSSION_READY, Phase.DISCUSSION}

PHASE_PROMPTS = {
    Phase.LOBBY: "Join with the room code",
    Phase.THINK: "Think on your own first",
    Phase.SCAN: "Mapping what the room knows",
    Phase.DIALOGUE: "Explore your reasoning",
    Phase.REVISE: "Revise your answer",
    Phase.CURATE: "Gathering the room's thinking",
    Phase.ENDED: "Session ended",
}
