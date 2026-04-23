# HITL Approval Handler Skill

**Tier:** Silver  
**Purpose:** Human-In-The-Loop approval workflow for sensitive actions (emails, posts, payments)

---

## How It Works

1. **Request Creation:** Skills write approval requests to `/Pending_Approval/[action_type]_[date].md`
2. **Human Review:** User reviews and moves file to `/Approved/` or `/Rejected/`
3. **Execution:** Handler detects moved files and executes via MCP
4. **Logging:** All actions logged to `/Logs/hitl_[date].md`

---

## YAML Frontmatter Format

```yaml
---
type: email_draft | linkedin_post | payment_request
details: {json_payload}
status: pending | approved | rejected
created: [ISO timestamp]
reviewed_by: [user_name]
---
```

---

## Usage

### Command
```
@HITL Approval Handler check Pending_Approval
```

### Or run directly:
```bash
python Skills/hitl_approval_handler.py
```

### With PM2 (continuous monitoring):
```bash
pm2 start Skills/hitl_approval_handler.py --name "hitl_handler" --interpreter python
```

---

## Integration Points

| Skill | Integration |
|-------|-------------|
| Auto LinkedIn Poster | Draft posts require approval before publishing |
| Email MCP Server | Email drafts require approval before sending |
| Payment Watcher | Payments >$500 require approval (Company Handbook) |

---

## Workflow

```
[Skill Request] → /Pending_Approval/
       ↓
[Human Review] → Move to /Approved/ or /Rejected/
       ↓
[HITL Handler] → Detect change → Execute or Log
       ↓
[Complete] → Log to /Logs/hitl_[date].md
```

---

## Test Instructions

1. Create test approval request in `/Pending_Approval/`
2. Run: `python Skills/hitl_approval_handler.py`
3. Move file to `/Approved/`
4. Re-run handler to execute
5. Check `/Logs/` for execution log

---

## Files

| File | Path |
|------|------|
| Skill Doc | `Skills/hitl_approval_handler.md` |
| Script | `Skills/hitl_approval_handler.py` |
