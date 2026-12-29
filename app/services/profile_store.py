from __future__ import annotations

import json
from typing import Literal
from app.config import Settings, settings
from app.schemas.cv import MasterCV

ProfileMode = Literal["private", "demo"]


class ProfileStore:
    """Manages Master CV JSON and Extended Evidence Markdown with strict Private vs Demo isolation."""

    def __init__(self, cfg: Settings = settings) -> None:
        self.cfg = cfg

    def has_private_profile(self) -> bool:
        return self.cfg.private_master_cv_path.exists()

    def resolve_mode(self, requested_mode: str | None) -> ProfileMode:
        if requested_mode == "private":
            return "private"
        if requested_mode == "demo":
            return "demo"
        return "private" if self.has_private_profile() else "demo"

    def load_master_cv(self, mode: ProfileMode) -> MasterCV:
        path = self.cfg.private_master_cv_path if mode == "private" else self.cfg.demo_master_cv_path
        if not path.exists():
            if mode == "private":
                return MasterCV()
            raise FileNotFoundError(f"Demo Master CV not found at {path}")
        raw = json.loads(path.read_text(encoding="utf-8"))
        return MasterCV.model_validate(raw)

    def save_private_master_cv(self, cv: MasterCV) -> None:
        self.cfg.private_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.private_master_cv_path.write_text(
            json.dumps(cv.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def load_extended_evidence(self, mode: ProfileMode) -> str:
        path = self.cfg.private_evidence_path if mode == "private" else self.cfg.demo_evidence_path
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def save_private_extended_evidence(self, markdown_text: str) -> None:
        self.cfg.private_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.private_evidence_path.write_text(markdown_text, encoding="utf-8")

    def initialise_private_from_demo(self) -> MasterCV:
        """Optionally copy the synthetic demo CV as a starting template into data/private/."""
        demo_cv = self.load_master_cv("demo")
        self.save_private_master_cv(demo_cv)
        demo_ev = self.load_extended_evidence("demo")
        if not self.cfg.private_evidence_path.exists():
            self.save_private_extended_evidence(demo_ev)
        return demo_cv
