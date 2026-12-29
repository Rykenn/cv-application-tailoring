/* ==========================================================================
   Alpine.js Tailor Workspace Store
   - Mirrors Python resolve_approved_cv() deterministically for <16ms Live Preview
   - Word-level inline diff highlighter
   - Debounced auto-save to PATCH /applications/{id}/cv-state + flush hooks
   ========================================================================== */

(function () {
  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // Lightweight LCS word-level diff (bounded for crisp UI rendering)
  function computeWordDiffHtml(originalText, revisedText) {
    const a = (originalText || "").match(/\S+|\s+/g) || [];
    const b = (revisedText || "").match(/\S+|\s+/g) || [];
    if (a.length === 0 && b.length === 0) return "";
    if (a.length * b.length > 90000) {
      return (
        '<span class="diff-del">' +
        escapeHtml(originalText) +
        '</span> <span class="diff-ins">' +
        escapeHtml(revisedText) +
        "</span>"
      );
    }

    const m = a.length;
    const n = b.length;
    const dp = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1));
    for (let i = m - 1; i >= 0; i--) {
      for (let j = n - 1; j >= 0; j--) {
        if (a[i] === b[j]) {
          dp[i][j] = dp[i + 1][j + 1] + 1;
        } else {
          dp[i][j] = dp[i + 1][j] >= dp[i][j + 1] ? dp[i + 1][j] : dp[i][j + 1];
        }
      }
    }

    const parts = [];
    let i = 0;
    let j = 0;
    while (i < m && j < n) {
      if (a[i] === b[j]) {
        parts.push(escapeHtml(a[i]));
        i++;
        j++;
      } else if (dp[i + 1][j] >= dp[i][j + 1]) {
        parts.push('<del class="diff-del">' + escapeHtml(a[i]) + "</del>");
        i++;
      } else {
        parts.push('<ins class="diff-ins">' + escapeHtml(b[j]) + "</ins>");
        j++;
      }
    }
    while (i < m) {
      parts.push('<del class="diff-del">' + escapeHtml(a[i]) + "</del>");
      i++;
    }
    while (j < n) {
      parts.push('<ins class="diff-ins">' + escapeHtml(b[j]) + "</ins>");
      j++;
    }
    return parts.join("");
  }

  function splitParagraphs(text) {
    return String(text || "")
      .replace(/\r\n/g, "\n")
      .split("\n\n")
      .map((p) => p.trim())
      .filter(Boolean);
  }

  window.tailorWorkspace = function () {
    const el = document.getElementById("tailor-bootstrap");
    const boot = el ? JSON.parse(el.textContent || "{}") : {};
    const decisions = Object.assign(
      {
        header: { status: "pending", custom_text: "" },
        summary: { status: "pending", custom_text: "" },
        skill_groups: {},
        bullets: {},
        additions: {},
        custom_bullets: [],
        hidden_sections: [],
      },
      boot.decisions || {}
    );

    return {
      appId: boot.app_id || "",
      master: boot.master_cv || {},
      proposal: boot.proposal || null,
      decisions: decisions,
      approvedHash: boot.approved_cv_hash || "",

      // UI state
      mobileView: "editor",
      summaryDiffMode: "inline", // 'inline' | 'side'
      editingHeader: false,
      editingSummary: false,
      editingSkillGroups: {},
      editingBullets: {},
      editingAdditions: {},
      addingCustomForRole: {},
      newCustomText: {},
      expandedEvidence: {},

      // Save state
      saveState: "saved", // 'saved' | 'dirty' | 'saving' | 'error'
      _saveTimer: null,

      init() {
        const self = this;
        window.__tailorFlush = async () => {
          if (self.saveState === "dirty" || self._saveTimer) {
            await self.saveNow();
          }
        };
        window.__tailorFlushSync = () => {
          if (self.saveState === "dirty" || self._saveTimer) {
            clearTimeout(self._saveTimer);
            self._saveTimer = null;
            try {
              fetch(`/applications/${self.appId}/cv-state`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(self.decisions),
                keepalive: true,
              });
              self.saveState = "saved";
            } catch (_) {}
          }
        };
      },

      scheduleSave() {
        this.saveState = "dirty";
        if (this._saveTimer) clearTimeout(this._saveTimer);
        this._saveTimer = setTimeout(() => {
          this.saveNow();
        }, 480);
      },

      async saveNow() {
        if (this._saveTimer) {
          clearTimeout(this._saveTimer);
          this._saveTimer = null;
        }
        this.saveState = "saving";
        try {
          const resp = await fetch(`/applications/${this.appId}/cv-state`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(this.decisions),
          });
          if (!resp.ok) throw new Error("HTTP " + resp.status);
          const data = await resp.json();
          if (data.approved_cv_hash) this.approvedHash = data.approved_cv_hash;
          this.saveState = "saved";
        } catch (err) {
          console.error("Auto-save failed:", err);
          this.saveState = "error";
        }
      },

      async flushAndNavigate(url) {
        if (this.saveState === "dirty" || this._saveTimer) {
          await this.saveNow();
        }
        window.location.href = url;
      },

      // ── Decision Helpers ──────────────────────────────────────────────────

      setHeaderStatus(status) {
        this.decisions.header.status = status;
        if (status !== "edited") this.editingHeader = false;
        this.scheduleSave();
      },

      startEditHeader() {
        if (!this.decisions.header.custom_text) {
          this.decisions.header.custom_text =
            this.decisions.header.status === "accepted" && this.proposal?.header?.proposed_headline
              ? this.proposal.header.proposed_headline
              : this.master?.header?.headline || "";
        }
        this.decisions.header.status = "edited";
        this.editingHeader = true;
        this.scheduleSave();
      },

      setSummaryStatus(status) {
        this.decisions.summary.status = status;
        if (status !== "edited") this.editingSummary = false;
        this.scheduleSave();
      },

      startEditSummary() {
        if (!this.decisions.summary.custom_text) {
          this.decisions.summary.custom_text =
            this.decisions.summary.status === "accepted" && this.proposal?.summary?.proposed_summary
              ? this.proposal.summary.proposed_summary
              : this.master?.summary || "";
        }
        this.decisions.summary.status = "edited";
        this.editingSummary = true;
        this.scheduleSave();
      },

      getSkillGroupProposal(sgId) {
        if (!this.proposal || !this.proposal.skill_groups) return null;
        return this.proposal.skill_groups.find((sg) => sg.group_id === sgId) || null;
      },

      getSkillGroupDecision(sgId) {
        if (!this.decisions.skill_groups[sgId]) {
          this.decisions.skill_groups[sgId] = { status: "pending", custom_skills: [] };
        }
        return this.decisions.skill_groups[sgId];
      },

      setSkillGroupStatus(sgId, status) {
        const d = this.getSkillGroupDecision(sgId);
        d.status = status;
        if (status !== "edited") this.editingSkillGroups[sgId] = false;
        this.scheduleSave();
      },

      startEditSkillGroup(sg) {
        const d = this.getSkillGroupDecision(sg.id);
        const prop = this.getSkillGroupProposal(sg.id);
        if (!d.custom_skills || d.custom_skills.length === 0) {
          d.custom_skills =
            d.status === "accepted" && prop
              ? [...prop.ordered_skills]
              : [...(sg.skills || [])];
        }
        d.status = "edited";
        this.editingSkillGroups[sg.id] = true;
        this.scheduleSave();
      },

      updateCustomSkills(sgId, csv) {
        const d = this.getSkillGroupDecision(sgId);
        d.status = "edited";
        d.custom_skills = csv
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        this.scheduleSave();
      },

      getRoleProposal(roleId) {
        if (!this.proposal || !this.proposal.roles) return null;
        return this.proposal.roles.find((r) => r.role_id === roleId) || null;
      },

      getBulletProposal(roleId, bulletId) {
        const rp = this.getRoleProposal(roleId);
        if (!rp) return null;
        return rp.bullets.find((b) => b.source_bullet_id === bulletId) || null;
      },

      getRoleAdditions(roleId) {
        const rp = this.getRoleProposal(roleId);
        if (!rp) return [];
        return rp.bullets.filter((b) => b.action === "add");
      },

      getBulletDecision(bulletId) {
        if (!this.decisions.bullets[bulletId]) {
          this.decisions.bullets[bulletId] = { status: "pending", custom_text: "", hidden: false };
        }
        return this.decisions.bullets[bulletId];
      },

      setBulletStatus(bulletId, status) {
        const d = this.getBulletDecision(bulletId);
        d.status = status;
        d.hidden = false;
        if (status !== "edited") this.editingBullets[bulletId] = false;
        this.scheduleSave();
      },

      toggleHideBullet(bulletId) {
        const d = this.getBulletDecision(bulletId);
        d.hidden = !d.hidden;
        if (d.hidden) this.editingBullets[bulletId] = false;
        this.scheduleSave();
      },

      startEditBullet(roleId, origBullet) {
        const d = this.getBulletDecision(origBullet.id);
        const bp = this.getBulletProposal(roleId, origBullet.id);
        if (!d.custom_text) {
          d.custom_text =
            d.status === "accepted" && bp && bp.action !== "hide"
              ? bp.proposed_text
              : origBullet.text;
        }
        d.status = "edited";
        d.hidden = false;
        this.editingBullets[origBullet.id] = true;
        this.scheduleSave();
      },

      getAdditionDecision(propId) {
        if (!this.decisions.additions[propId]) {
          this.decisions.additions[propId] = { status: "pending", custom_text: "", hidden: false };
        }
        return this.decisions.additions[propId];
      },

      setAdditionStatus(propId, status) {
        const d = this.getAdditionDecision(propId);
        d.status = status;
        d.hidden = false;
        if (status !== "edited") this.editingAdditions[propId] = false;
        this.scheduleSave();
      },

      startEditAddition(bp) {
        const d = this.getAdditionDecision(bp.proposal_id);
        if (!d.custom_text) d.custom_text = bp.proposed_text;
        d.status = "edited";
        this.editingAdditions[bp.proposal_id] = true;
        this.scheduleSave();
      },

      addCustomBullet(roleId) {
        const txt = (this.newCustomText[roleId] || "").trim();
        if (!txt) return;
        this.decisions.custom_bullets.push({
          id: "manual_" + Date.now().toString(36),
          role_id: roleId,
          text: txt,
        });
        this.newCustomText[roleId] = "";
        this.addingCustomForRole[roleId] = false;
        this.scheduleSave();
      },

      removeCustomBullet(customId) {
        this.decisions.custom_bullets = this.decisions.custom_bullets.filter((b) => b.id !== customId);
        this.scheduleSave();
      },

      toggleSectionVisibility(sectionKey) {
        const idx = this.decisions.hidden_sections.indexOf(sectionKey);
        if (idx >= 0) {
          this.decisions.hidden_sections.splice(idx, 1);
        } else {
          this.decisions.hidden_sections.push(sectionKey);
        }
        this.scheduleSave();
      },

      isSectionVisible(sectionKey) {
        return !this.decisions.hidden_sections.includes(sectionKey);
      },

      acceptAllVerified() {
        if (!this.proposal) return;
        if (this.decisions.header.status === "pending") this.decisions.header.status = "accepted";
        if (this.decisions.summary.status === "pending") this.decisions.summary.status = "accepted";

        for (const sg of this.proposal.skill_groups || []) {
          const d = this.getSkillGroupDecision(sg.group_id);
          const hasFlag = (sg.added_from_evidence || []).some((a) => a.verification_status !== "verified");
          if (d.status === "pending" && !hasFlag) {
            d.status = "accepted";
          }
        }

        for (const rp of this.proposal.roles || []) {
          for (const bp of rp.bullets || []) {
            if (bp.action === "keep") continue;
            if (bp.verification_status !== "verified" || bp.metric_warning) continue;
            if (bp.action === "add") {
              const d = this.getAdditionDecision(bp.proposal_id);
              if (d.status === "pending") d.status = "accepted";
            } else if (bp.source_bullet_id) {
              const d = this.getBulletDecision(bp.source_bullet_id);
              if (d.status === "pending" && !d.hidden) d.status = "accepted";
            }
          }
        }
        this.scheduleSave();
      },

      diffHtml(orig, rev) {
        return computeWordDiffHtml(orig, rev);
      },

      // ── Live Deterministic Approved CV Resolver (mirrors Python exactly) ──
      get resolvedCV() {
        const m = this.master || {};
        const p = this.proposal;
        const d = this.decisions;

        // 1. Header
        const header = Object.assign({}, m.header || {});
        if (p) {
          if (d.header.status === "accepted" && p.header?.proposed_headline) {
            header.headline = p.header.proposed_headline.trim();
          } else if (d.header.status === "edited" && d.header.custom_text.trim()) {
            header.headline = d.header.custom_text.trim();
          }
        }

        // 2. Summary
        let summaryText = m.summary || "";
        if (p) {
          if (d.summary.status === "accepted" && p.summary?.proposed_summary) {
            summaryText = p.summary.proposed_summary.trim();
          } else if (d.summary.status === "edited" && d.summary.custom_text.trim()) {
            summaryText = d.summary.custom_text.trim();
          }
        }

        // 3. Skill groups
        const skill_groups = [];
        if (this.isSectionVisible("skills")) {
          for (const sg of m.skill_groups || []) {
            const sgDec = d.skill_groups[sg.id];
            const sgProp = this.getSkillGroupProposal(sg.id);
            let skills = sg.skills || [];
            if (sgDec && sgDec.status === "edited") {
              skills = (sgDec.custom_skills || []).filter(Boolean);
            } else if (sgDec && sgDec.status === "accepted" && sgProp) {
              skills = (sgProp.ordered_skills || []).filter(Boolean);
            }
            if (skills.length > 0) {
              skill_groups.push({ id: sg.id, category: sg.category, skills });
            }
          }
        }

        // 4. Experience
        const experience = [];
        for (const comp of m.experience || []) {
          const roles = [];
          for (const role of comp.roles || []) {
            const finalBullets = [];
            for (const origB of role.bullets || []) {
              const bDec = d.bullets[origB.id];
              const bp = this.getBulletProposal(role.id, origB.id);
              if (bDec) {
                if (bDec.hidden) continue;
                if (bDec.status === "edited" && bDec.custom_text.trim()) {
                  finalBullets.push({ id: origB.id, text: bDec.custom_text.trim() });
                } else if (bDec.status === "accepted" && bp) {
                  if (bp.action === "hide") continue;
                  finalBullets.push({ id: origB.id, text: bp.proposed_text.trim() });
                } else {
                  finalBullets.push({ id: origB.id, text: origB.text });
                }
              } else {
                finalBullets.push({ id: origB.id, text: origB.text });
              }
            }

            // Accepted / edited additions
            for (const addBp of this.getRoleAdditions(role.id)) {
              const aDec = d.additions[addBp.proposal_id];
              if (aDec && !aDec.hidden) {
                if (aDec.status === "accepted" && addBp.proposed_text.trim()) {
                  finalBullets.push({ id: addBp.proposal_id, text: addBp.proposed_text.trim() });
                } else if (aDec.status === "edited" && aDec.custom_text.trim()) {
                  finalBullets.push({ id: addBp.proposal_id, text: aDec.custom_text.trim() });
                }
              }
            }

            // Manual custom bullets
            for (const cb of d.custom_bullets || []) {
              if (cb.role_id === role.id && cb.text.trim()) {
                finalBullets.push({ id: cb.id, text: cb.text.trim() });
              }
            }

            roles.push({
              id: role.id,
              title: role.title,
              start_date: role.start_date,
              end_date: role.end_date,
              context: role.context,
              bullets: finalBullets,
            });
          }
          experience.push({
            id: comp.id,
            company: comp.company,
            location: comp.location,
            start_date: comp.start_date,
            end_date: comp.end_date,
            roles,
          });
        }

        return {
          header,
          summary_paragraphs: splitParagraphs(summaryText),
          skill_groups,
          experience,
          education: this.isSectionVisible("education") ? m.education || [] : [],
          certifications: this.isSectionVisible("certifications") ? m.certifications || [] : [],
          projects: this.isSectionVisible("projects") ? m.projects || [] : [],
          interests: this.isSectionVisible("interests") ? m.interests || [] : [],
        };
      },

      get reviewProgress() {
        if (!this.proposal) return { reviewed: 0, total: 0 };
        let total = 2;
        let reviewed = 0;
        if (this.decisions.header.status !== "pending") reviewed++;
        if (this.decisions.summary.status !== "pending") reviewed++;

        for (const sg of this.proposal.skill_groups || []) {
          total++;
          if ((this.decisions.skill_groups[sg.group_id]?.status || "pending") !== "pending") reviewed++;
        }
        for (const rp of this.proposal.roles || []) {
          for (const bp of rp.bullets || []) {
            if (bp.action === "keep") continue;
            total++;
            if (bp.action === "add") {
              if ((this.decisions.additions[bp.proposal_id]?.status || "pending") !== "pending") reviewed++;
            } else if (bp.source_bullet_id) {
              const bd = this.decisions.bullets[bp.source_bullet_id];
              if (bd && (bd.status !== "pending" || bd.hidden)) reviewed++;
            }
          }
        }
        return { reviewed, total };
      },
    };
  };
})();
