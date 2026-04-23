# Ralph Wiggum Loop Runner - Gold Tier

**Tier:** Gold
**Purpose:** Autonomous multi-step task execution with intelligent loop control

---

## Overview

The Ralph Wiggum Loop Runner extends the basic loop concept to handle complex multi-step workflows:

```
Sales Lead → Classify → Draft Post → Request Approval → Wait → Execute → Publish → Log → Done
```

---

## Features

| Feature | Description |
|---------|-------------|
| **Multi-Step Workflows** | Handles 10+ predefined steps |
| **Max Iterations** | Configurable (default: 20) |
| **State Tracking** | Maintains execution state across iterations |
| **Audit Logging** | Full audit trail of all actions |
| **Error Recovery** | Graceful degradation on failures |
| **TASK_COMPLETE** | Clear signal on successful completion |
| **File Movement** | Automatic file organization on completion |

---

## Workflow Steps

| Step | Description |
|------|-------------|
| `scan` | Scan Needs_Actions for items |
| `classify` | Classify items (personal/business) |
| `route` | Route to HITL or Auto processors |
| `generate_summary` | Generate social media summaries |
| `generate_draft` | Generate Twitter/post drafts |
| `request_approval` | Check for pending approvals |
| `wait_approval` | Wait for human approval (non-blocking) |
| `execute_approved` | Execute approved items via HITL |
| `publish` | Move completed items to Done |
| `log_result` | Log session results |
| `move_to_done` | Final cleanup |

---

## Usage

### Command Line

```bash
# Basic usage
python tools/ralph_loop_runner.py "Process multi-step task in Needs_Action"

# With custom max iterations
python tools/ralph_loop_runner.py "Process sales leads" --max-iterations 20

# Quiet mode
python tools/ralph_loop_runner.py "Process items" --quiet
```

### As Module

```python
from tools.ralph_loop_runner import RalphLoopRunner

# Create runner
runner = RalphLoopRunner(max_iterations=20)

# Execute task
result = runner.execute("Process sales leads")

# Check result
if result["status"] == "completed":
    print("TASK_COMPLETE")
    print(f"Iterations: {result['iterations']}")
    print(f"Items completed: {result['state']['items_completed']}")
```

---

## Integration Points

| Component | Integration |
|-----------|-------------|
| Cross Domain Integrator | Classification and routing |
| HITL Approval Handler | Execute approved items |
| Social Summary Generator | Generate summaries |
| Twitter Post Generator | Generate drafts |
| Audit Logger | Full audit trail |

---

## Test Guide

### Test 1: Basic Multi-Step Execution

**Goal:** Verify complete workflow execution

1. **Create test multi-step file:**
   ```bash
   # Create a sales lead file
   echo "---
   type: sales_lead
   source: test
   ---
   
   # Sales Lead Test
   
   This is a test sales lead for multi-step processing.
   
   Company: Test Corp
   Budget: $5000
   Timeline: 2 weeks
   " > Needs_Actions/test_multistep_sales.md
   ```

2. **Run Ralph Loop:**
   ```bash
   python tools/ralph_loop_runner.py "Process multi-step task in Needs_Action" --max-iterations 20
   ```

3. **Verify output:**
   - Check for `TASK_COMPLETE` message
   - Verify items moved to appropriate folders
   - Check session log: `Logs/ralph_session_*.json`

---

### Test 2: Approval Workflow

**Goal:** Test waiting for human approval

1. **Create file requiring approval:**
   ```bash
   echo "---
   type: email_draft
   status: pending
   ---
   
   # Email Requiring Approval
   
   This needs human approval before sending.
   " > Pending_Approval/test_approval.md
   ```

2. **Run Ralph Loop:**
   ```bash
   python tools/ralph_loop_runner.py "Process approvals" --max-iterations 10
   ```

3. **Observe waiting behavior:**
   - Loop should detect pending approval
   - Status shows `waiting_approval`

4. **Manually approve:**
   ```bash
   # Move to Approved folder
   move Pending_Approval\test_approval.md Approved\
   ```

5. **Re-run loop:**
   ```bash
   python tools/ralph_loop_runner.py "Process approvals" --max-iterations 5
   ```

6. **Verify execution:**
   - Approved item should be executed
   - Moved to Done folder

---

### Test 3: Max Iterations Limit

**Goal:** Verify max iterations enforcement

1. **Create multiple test files:**
   ```bash
   for i in {1..5}; do
     echo "Test file $i" > Needs_Actions/test_$i.md
   done
   ```

2. **Run with low iteration limit:**
   ```bash
   python tools/ralph_loop_runner.py "Process items" --max-iterations 3
   ```

3. **Verify:**
   - Loop stops at 3 iterations
   - Status shows `max_iterations` or `in_progress`
   - Session log shows iteration count

---

### Test 4: Error Recovery

**Goal:** Verify graceful error handling

1. **Create problematic file:**
   ```bash
   # Create file with invalid content
   echo "Invalid binary content" > Needs_Actions/corrupted.md
   ```

2. **Run loop:**
   ```bash
   python tools/ralph_loop_runner.py "Process items" --max-iterations 10
   ```

3. **Verify:**
   - Error logged but loop continues
   - Other items still processed
   - Error count in session log

---

## Session Log Format

```json
{
  "session_id": "ralph_20260313_103045",
  "timestamp": "2026-03-13T10:30:45",
  "iterations": 15,
  "status": "completed",
  "state": {
    "items_processed": 10,
    "items_pending": 0,
    "items_approved": 5,
    "items_completed": 5,
    "errors": [],
    "steps_executed": [
      {"step": "scan", "timestamp": "...", "iteration": 1},
      {"step": "classify", "timestamp": "...", "iteration": 1},
      ...
    ],
    "start_time": "2026-03-13T10:30:00",
    "end_time": "2026-03-13T10:32:00"
  },
  "context_summary": {
    "items_processed": 10,
    "personal": 4,
    "business": 6,
    "approved": 5,
    "completed": 5
  }
}
```

---

## Output Messages

| Message | Meaning |
|---------|---------|
| `TASK_COMPLETE` | All items processed successfully |
| `Max iterations reached` | Stopped at iteration limit |
| `Waiting for human approval` | Items pending in /Pending_Approval/ |
| `Too many errors, stopping` | Error threshold exceeded |

---

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Task completed successfully |
| 1 | Task incomplete or failed |

---

## Files

| File | Path |
|------|------|
| Loop Runner | `tools/ralph_loop_runner.py` |
| Session Logs | `Logs/ralph_session_[session_id].json` |
| Audit Logs | `Logs/audit_[date].json` |

---

## Best Practices

1. **Set appropriate max_iterations:**
   - Simple tasks: 5-10 iterations
   - Complex workflows: 15-20 iterations
   - Approval-heavy: 20+ iterations

2. **Monitor session logs:**
   ```bash
   # View latest session
   type Logs\ralph_session_*.json
   ```

3. **Check audit trail:**
   ```bash
   # View today's audit log
   type Logs\audit_20260313.json
   ```

4. **Use verbose mode for debugging:**
   ```bash
   # Don't use --quiet for first runs
   python tools/ralph_loop_runner.py "Task" --max-iterations 20
   ```

---

## Troubleshooting

### Loop doesn't complete

1. Check for items stuck in /Pending_Approval/
2. Increase max_iterations
3. Check session log for stuck steps

### Too many errors

1. Check error details in session log
2. Verify skill modules are available
3. Check file permissions

### Items not moving to Done

1. Verify approval workflow completed
2. Check if items are in Approved folder
3. Review publish step in session log

---

## Example Output

```
[10:30:45] [INFO] Starting Ralph Wiggum Loop Runner
[10:30:45] [INFO] Task: Process multi-step task in Needs_Action
[10:30:45] [INFO] Max iterations: 20
============================================================
[10:30:46] [INFO] Loaded: Cross Domain Integrator
[10:30:46] [INFO] Loaded: HITL Approval Handler

============================================================
[Iteration 1/20]
============================================================
[10:30:47] [INFO] Executing step: scan
[10:30:47] [INFO] Scanning Needs_Actions directory...
[10:30:47] [INFO] Found 5 items to process

============================================================
[Iteration 2/20]
============================================================
[10:30:48] [INFO] Executing step: classify
[10:30:48] [INFO] Classifying items...
[10:30:48] [INFO] Classified: 2 personal, 3 business

...

============================================================
[Iteration 10/20]
============================================================
[10:31:30] [INFO] Executing step: publish
[10:31:30] [INFO] Moving 5 items to Done

============================================================
[SUCCESS] TASK_COMPLETE
============================================================
Iterations: 10
Items processed: 5
Items completed: 5
Errors: 0
Duration: 45.23s
============================================================
```

---

*Ralph Wiggum Loop Runner - Gold Tier*
