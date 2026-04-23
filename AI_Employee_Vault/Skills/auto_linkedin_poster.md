# Auto LinkedIn Poster Skill

**Tier:** Silver  
**Purpose:** Automatically draft LinkedIn posts from sales/business leads detected in /Needs_Actions

---

## How It Works

1. Scans `/Needs_Actions` for messages with keywords: `sales`, `client`, `project`
2. Extracts service/benefit information from the lead
3. Drafts a professional LinkedIn post following Company Handbook guidelines
4. Saves draft to `/Plans/` with YAML frontmatter
5. Moves draft to `/Pending_Approval/` for Human-In-The-Loop (HITL) approval

---

## Usage

### Command
```
@Auto LinkedIn Poster process sales lead
```

### Or run directly:
```bash
python skills/auto_linkedin_poster.py
```

### With PM2:
```bash
pm2 start skills/auto_linkedin_poster.py --name "linkedin_poster" --interpreter python
```

---

## Configuration

- **Scan Interval:** 300 seconds (5 minutes)
- **Keywords:** sales, client, project, business, lead
- **Output Folder:** `/Plans/` (drafts), `/Pending_Approval/` (awaiting approval)
- **Language Policy:** Polite, professional (per Company_Handbook.md)

---

## Output Format

Drafts are saved as markdown with YAML frontmatter:

```yaml
---
type: linkedin_post_draft
source: [original_need_action_file]
created: [ISO timestamp]
status: pending_approval
keywords: [matched keywords]
---
```

---

## Approval Workflow

1. Draft created in `/Plans/`
2. Moved to `/Pending_Approval/` for review
3. Human reviewer approves/rejects
4. On approval, post can be published to LinkedIn

---

## Test Instructions

1. Create a test file in `/Needs_Actions/` with sales-related content
2. Run: `python skills/auto_linkedin_poster.py`
3. Check `/Pending_Approval/` for generated draft
4. Review and approve the draft post
