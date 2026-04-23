# Cross Domain Integrator Skill

**Tier:** Gold
**Purpose:** Unified integration of personal (Gmail, WhatsApp) and business (LinkedIn, Twitter, Facebook) communications in one flow

---

## How It Works

1. **Scan:** Monitors `/Needs_Action` folder for new items
2. **Classify:** Uses Task Analyzer logic to categorize as:
   - **Personal:** Email/message communications (Gmail, WhatsApp)
   - **Business:** Sales leads, project updates, client communications (LinkedIn, Twitter, Facebook)
3. **Route:**
   - **Personal → HITL:** Routes to Human-In-The-Loop for manual review
   - **Business → Auto:** Routes to Auto LinkedIn Poster or similar business automation
4. **Log:** Creates unified cross-domain summary in `/Logs/cross_domain_[date].md`

---

## Classification Rules

| Domain | Type | Keywords | Routing |
|--------|------|----------|---------|
| Personal | Gmail | email, message, personal, family, friend | HITL |
| Personal | WhatsApp | whatsapp, chat, message, text | HITL |
| Business | LinkedIn | sales, client, project, business, lead, partnership | Auto LinkedIn Poster |
| Business | Twitter | tweet, twitter, social, marketing | Auto Social Poster |
| Business | Facebook | facebook, fb, social, page | Auto Social Poster |

---

## Usage

### Command
```
@Cross Domain Integrator process Needs_Action
```

### Or run directly:
```bash
python Skills/cross_domain_integrator.py
```

### With PM2 (continuous monitoring):
```bash
pm2 start Skills/cross_domain_integrator.py --name "cross_domain" --interpreter python
```

---

## Integration Points

| Skill | Integration |
|-------|-------------|
| Task Analyzer | Uses classification logic for item type detection |
| HITL Approval Handler | Routes personal items for human review |
| Auto LinkedIn Poster | Routes business/sales items for automated posting |

---

## Output Format

### Cross-Domain Log (`/Logs/cross_domain_[date].md`)

```markdown
# Cross-Domain Integration Log - [Date]

## Summary
- **Total Items Processed:** [count]
- **Personal Items:** [count]
- **Business Items:** [count]

## Personal Domain (HITL)
| Time | Source | Type | Status |
|------|--------|------|--------|
| HH:MM | Gmail | Email | Routed to HITL |

## Business Domain (Auto)
| Time | Source | Type | Status |
|------|--------|------|--------|
| HH:MM | LinkedIn | Sales Lead | Routed to Auto Poster |

## Actions Taken
- [List of routing actions]

## Pending Review
- [Items awaiting HITL approval]
```

---

## Workflow

```
[Needs_Action] → [Classify]
       ↓
   ┌───────┴───────┐
   ↓               ↓
[Personal]     [Business]
   ↓               ↓
[HITL]      [Auto LinkedIn Poster]
   ↓               ↓
[Logs] ←─────[Cross-Domain Summary]
```

---

## YAML Frontmatter Format (for routed items)

```yaml
---
domain: personal | business
source: gmail | whatsapp | linkedin | twitter | facebook
original_file: [filename]
classification: [type]
routed_to: hitl | auto_linkedin_poster
processed: [ISO timestamp]
---
```

---

## Test Instructions

1. Create test files in `/Needs_Action/`:
   - Personal: `gmail_test.md` with email content
   - Business: `linkedin_sales.md` with sales lead content
2. Run: `python Skills/cross_domain_integrator.py`
3. Check:
   - `/Pending_Approval/` for personal items (HITL)
   - `/Plans/` for business items (Auto Poster drafts)
   - `/Logs/cross_domain_[date].md` for unified summary

---

## Files

| File | Path |
|------|------|
| Skill Doc | `Skills/cross_domain_integrator.md` |
| Script | `Skills/cross_domain_integrator.py` |

---

## Example Usage

```
@Cross Domain Integrator process Needs_Action
```

This will:
1. Scan all files in `/Needs_Action`
2. Classify each as personal or business
3. Route personal items to HITL workflow
4. Route business items to Auto LinkedIn Poster
5. Generate unified log at `/Logs/cross_domain_[date].md`
