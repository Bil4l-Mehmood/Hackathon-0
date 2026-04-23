# Audit Logger Skill

**Tier:** Gold
**Purpose:** Centralized audit logging for all skills and watchers with 90-day retention and weekly summaries

---

## How It Works

1. **Log Format:** Every action logged to `/Logs/audit_[date].json` with fields:
   - `timestamp`: ISO 8601 timestamp
   - `action_type`: Type of action (process, classify, route, generate, etc.)
   - `actor`: Skill/watcher name
   - `session_id`: Unique session identifier
   - `target`: Target of action (file, directory, etc.)
   - `parameters`: Action parameters
   - `approval_status`: pending/approved/rejected/not_required
   - `result`: success/failed/skipped/partial/in_progress

2. **Integration:** All skills call logger on start/end of operations

3. **Retention:** Auto-cleanup logs older than 90 days

4. **Summary:** Weekly audit summary included in CEO Briefing

---

## Log Entry Format

```json
{
  "timestamp": "2026-03-13T10:30:45.123456",
  "action_type": "process",
  "actor": "cross_domain_integrator",
  "session_id": "cross_domain_integrator_20260313_103045",
  "target": "Needs_Actions",
  "parameters": {
    "file_count": 5
  },
  "approval_status": "not_required",
  "result": "success",
  "details": {
    "items_processed": 5,
    "personal_count": 3,
    "business_count": 2,
    "duration_seconds": 1.45
  }
}
```

---

## Usage

### In Skills

```python
from utils.audit_logger import AuditLogger, audit_action

# Initialize logger
logger = AuditLogger("my_skill")

# Option 1: Manual start/end
logger.log_start(action_type="process", target="Needs_Actions")
# ... do work ...
logger.log_end(result="success", details={"items": 5})

# Option 2: Context manager
with audit_action(logger, "process", "Needs_Actions"):
    # ... do work ...
    pass

# Option 3: Quick log
from utils.audit_logger import log_audit
log_audit("my_skill", "classify", "file.md", result="success")
```

### Query Logs

```python
from utils.audit_logger import AuditLogger
from datetime import datetime, timedelta

logger = AuditLogger("audit_viewer")

# Get entries from last 7 days
end = datetime.now()
start = end - timedelta(days=7)
entries = logger.get_entries(start_date=start, end_date=end)

# Generate summary
summary = logger.generate_summary(start, end)
```

---

## Integration Points

| Skill | Integration |
|-------|-------------|
| Cross Domain Integrator | Logs classify, route actions |
| HITL Approval Handler | Logs approval decisions |
| Auto LinkedIn Poster | Logs post generation |
| Social Summary Generator | Logs summary generation |
| Twitter Post Generator | Logs tweet generation |
| Weekly Audit Briefer | Includes audit summary in briefing |
| All Watchers | Logs message detection and save |

---

## Weekly Summary in CEO Briefing

The Weekly Audit Briefer includes:

```markdown
## Audit Summary (Last 7 Days)

| Metric | Value |
|--------|-------|
| Total Actions | 1,234 |
| Success Rate | 98.5% |
| Errors | 18 |
| Avg Duration | 0.45s |

### By Actor
| Skill | Actions |
|-------|---------|
| gmail_watcher | 500 |
| cross_domain_integrator | 300 |
| hitl_approval_handler | 200 |

### Errors Requiring Attention
1. [timestamp] cross_domain_integrator - Failed to classify file.md
2. ...
```

---

## Retention Policy

- **Retention Period:** 90 days
- **Auto-Cleanup:** Every 10 log entries
- **Manual Cleanup:** `logger.cleanup_old_logs()`

---

## Query Examples

### Get All Actions by Actor

```python
entries = logger.get_entries(actor="gmail_watcher")
```

### Get Failed Actions

```python
entries = logger.get_entries(result="failed")
```

### Get Actions in Date Range

```python
from datetime import datetime, timedelta
end = datetime.now()
start = end - timedelta(days=7)
entries = logger.get_entries(start_date=start, end_date=end)
```

### Get Approval Statistics

```python
summary = logger.generate_summary(start, end)
print(summary["approval_stats"])
```

---

## Files

| File | Path |
|------|------|
| Utility Module | `utils/audit_logger.py` |
| Skill Doc | `Skills/audit_logger.md` |
| Log Files | `/Logs/audit_[YYYYMMDD].json` |

---

## Test Instructions

1. **Run a skill:**
   ```bash
   python Skills/cross_domain_integrator.py
   ```

2. **Check audit log:**
   ```bash
   type Logs\audit_20260313.json
   ```

3. **Query logs:**
   ```python
   from utils.audit_logger import AuditLogger
   from datetime import datetime, timedelta
   
   logger = AuditLogger("test")
   end = datetime.now()
   start = end - timedelta(days=1)
   entries = logger.get_entries(start_date=start, end_date=end)
   print(f"Found {len(entries)} entries")
   ```

4. **Generate summary:**
   ```python
   summary = logger.generate_summary(start, end)
   print(summary)
   ```

---

## Example Log Entries

```json
[
  {
    "timestamp": "2026-03-13T10:30:45.123456",
    "action_type": "process",
    "actor": "cross_domain_integrator",
    "session_id": "cross_domain_integrator_20260313_103045",
    "target": "Needs_Actions",
    "parameters": {},
    "approval_status": "not_required",
    "result": "success",
    "details": {
      "items_processed": 5,
      "personal_count": 3,
      "business_count": 2,
      "duration_seconds": 1.45
    }
  },
  {
    "timestamp": "2026-03-13T10:31:00.654321",
    "action_type": "classify",
    "actor": "cross_domain_integrator",
    "session_id": "cross_domain_integrator_20260313_103045",
    "target": "gmail_test.md",
    "parameters": {
      "domain": "personal",
      "source": "gmail"
    },
    "approval_status": "not_required",
    "result": "success",
    "details": {
      "confidence": "high",
      "duration_seconds": 0.02
    }
  },
  {
    "timestamp": "2026-03-13T10:32:15.789012",
    "action_type": "approve",
    "actor": "hitl_approval_handler",
    "session_id": "hitl_approval_handler_20260313_103200",
    "target": "personal_gmail_20260313_103045.md",
    "parameters": {
      "type": "email_draft"
    },
    "approval_status": "approved",
    "result": "success",
    "details": {
      "reviewed_by": "admin",
      "duration_seconds": 0.5
    }
  }
]
```

---

## Error Handling

- **File Lock:** Thread-safe JSON operations
- **Corrupt Log:** Creates new log if existing is corrupt
- **Missing Directory:** Auto-creates `/Logs/` directory
- **Cleanup Errors:** Logged but don't stop operation

---

## Performance

- **Write Time:** ~5ms per entry
- **Read Time:** ~10ms for today's log
- **Query Time:** ~50ms for 7-day range
- **Cleanup Time:** ~100ms for 90-day scan

---

*Audit Logger - Gold Tier Skill*
