"""Structured, reusable help content for every AIHM Workspace application."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AppGuide:
    purpose: str
    before_you_start: tuple[str, ...]
    steps: tuple[str, ...]
    review: tuple[str, ...]
    safety: str = ""
    video_status: str = "Video guide coming soon."


APP_GUIDES: dict[str, AppGuide] = {
    "pipeline": AppGuide(
        "Process recordings, build pose features, label movement, align cameras, and inspect synchronized measurements.",
        ("Choose a recording or an existing AIHM session.", "Confirm the participant, session, and camera details."),
        ("Open the workflow you need from Data Studio.", "Process raw video in Mode 0, or open existing processed data.",
         "Annotate, align, or review graphs, then save before leaving the workspace."),
        ("Check warnings and missing-pose sections.", "Confirm saved files belong to the intended session and recording."),
    ),
    "just_dance": AppGuide(
        "Practice rhythm, coordination, and movement consistency with music-led prompts.",
        ("Clear enough space to move safely.", "Place the camera where your full body remains visible."),
        ("Choose the routine and difficulty.", "Complete the short movement-range check.",
         "Follow the timing and pose cues, then finish the round."),
        ("Review timing accuracy, movement consistency, and replay similarity.",),
        "Stop if the space becomes obstructed or movement feels unsafe.",
    ),
    "spelling_bee": AppGuide(
        "Practice vocabulary, spelling, definitions, and recall without requiring a camera.",
        ("Choose a dictionary level, difficulty, and number of rounds.",),
        ("Listen to or read the word prompt and definition.", "Enter or say the spelling.",
         "Submit the answer and continue through the round."),
        ("Review correct answers, difficult words, and accuracy by difficulty.",),
    ),
    "math_challenge": AppGuide(
        "Practice arithmetic accuracy and recall with scalable difficulty.",
        ("Choose operations, difficulty, and number of rounds.",),
        ("Read each problem.", "Enter the answer and submit it.", "Review the explanation before continuing when needed."),
        ("Review accuracy, response time, and performance by operation.",),
    ),
    "vide_code": AppGuide(
        "Learn programming by completing focused coding lessons, editing a function, and running visible tests.",
        ("Choose a lesson that matches your current programming level.", "Read the task, expected behavior, and test hints before editing."),
        ("Complete the starter function.", "Run the visible tests.", "Use the feedback to refine the solution and move to the next lesson."),
        ("Review passing tests, failed cases, and the concepts covered by the lesson.",),
        "Only run code you understand; future project-import and multi-language runners should use isolated sandboxes.",
    ),
}


def guide_for(app_id: str) -> AppGuide | None:
    return APP_GUIDES.get(app_id)


def guides_markdown(apps) -> str:
    """Render guide content as a durable document using the current Hub ordering."""
    lines = ["# AIHM Workspace application guides", "", "Purpose and operating steps for every application in the AIHM Workspace.", ""]
    for app in apps:
        guide = guide_for(app.id)
        if guide is None:
            continue
        lines.extend((f"## {app.title}", "", guide.purpose, "", "### Before you start", ""))
        lines.extend(f"- {item}" for item in guide.before_you_start)
        lines.extend(("", "### How to use", ""))
        lines.extend(f"{index}. {item}" for index, item in enumerate(guide.steps, 1))
        lines.extend(("", "### Review", ""))
        lines.extend(f"- {item}" for item in guide.review)
        if guide.safety:
            lines.extend(("", "### Safety and notes", "", guide.safety))
        lines.extend(("", f"> {guide.video_status}", ""))
    return "\n".join(lines).rstrip() + "\n"

