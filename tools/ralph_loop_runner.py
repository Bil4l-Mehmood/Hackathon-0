#!/usr/bin/env python3
"""
Ralph Wiggum Loop Runner - Gold Tier
=====================================
Autonomous multi-step task execution with intelligent loop control.

Features:
- Handles multi-step workflows (e.g., sales lead → draft post → HITL → MCP → log)
- Max iterations: 20 (configurable)
- Integrates with Cross Domain Integrator and Audit Logger
- TASK_COMPLETE signal on success
- Automatic file movement on completion
- State tracking and recovery

Usage:
------
python tools/ralph_loop_runner.py "Process multi-step task in Needs_Action" --max-iterations 20

Or import as module:
from tools.ralph_loop_runner import RalphLoopRunner

runner = RalphLoopRunner(max_iterations=20)
result = runner.execute("Process sales leads")
"""

import os
import sys
import json
import time
import argparse
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from enum import Enum

# Add project root and utils to path
PROJECT_ROOT = Path(__file__).parent.parent
VAULT_ROOT = PROJECT_ROOT / "AI_Employee_Vault"
sys.path.insert(0, str(VAULT_ROOT / "utils"))
sys.path.insert(0, str(VAULT_ROOT / "Skills"))

from audit_logger import AuditLogger
from error_recovery import log_error, write_error_file, graceful_skip

# Configuration
NEEDS_ACTIONS_DIR = VAULT_ROOT / "Needs_Actions"
PLANS_DIR = VAULT_ROOT / "Plans"
PENDING_APPROVAL_DIR = VAULT_ROOT / "Pending_Approval"
APPROVED_DIR = VAULT_ROOT / "Approved"
DONE_DIR = VAULT_ROOT / "Done"
LOGS_DIR = VAULT_ROOT / "Logs"
SKILLS_DIR = VAULT_ROOT / "Skills"
TOOLS_DIR = VAULT_ROOT / "tools"

# Ensure directories exist
for dir_path in [NEEDS_ACTIONS_DIR, PLANS_DIR, PENDING_APPROVAL_DIR, APPROVED_DIR, DONE_DIR, LOGS_DIR, TOOLS_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)

# Component name
COMPONENT_NAME = "ralph_loop_runner"

# Initialize audit logger
audit_logger = AuditLogger(COMPONENT_NAME)


class TaskStatus(Enum):
    """Task execution status."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    WAITING_APPROVAL = "waiting_approval"
    MAX_ITERATIONS = "max_iterations"


class TaskStep(Enum):
    """Predefined task steps for multi-step workflows."""
    SCAN = "scan"
    CLASSIFY = "classify"
    ROUTE = "route"
    GENERATE_SUMMARY = "generate_summary"
    GENERATE_DRAFT = "generate_draft"
    REQUEST_APPROVAL = "request_approval"
    WAIT_APPROVAL = "wait_approval"
    EXECUTE_APPROVED = "execute_approved"
    PUBLISH = "publish"
    LOG_RESULT = "log_result"
    MOVE_TO_DONE = "move_to_done"
    CUSTOM = "custom"


class RalphLoopRunner:
    """Ralph Wiggum Loop Runner for autonomous multi-step task execution."""
    
    def __init__(self, max_iterations: int = 20, verbose: bool = True):
        """
        Initialize the loop runner.
        
        Args:
            max_iterations: Maximum number of loop iterations
            verbose: Print detailed output
        """
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.session_id = f"ralph_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.current_iteration = 0
        self.task_status = TaskStatus.PENDING
        self.current_step = TaskStep.SCAN
        self.state = {
            "items_processed": 0,
            "items_pending": 0,
            "items_approved": 0,
            "items_completed": 0,
            "errors": [],
            "steps_executed": [],
            "start_time": None,
            "end_time": None
        }
        
        # Skill modules (loaded dynamically)
        self._cross_domain = None
        self._hitl = None
        self._social_summary = None
        self._twitter_generator = None
        
    def log(self, message: str, level: str = "INFO"):
        """Print log message."""
        if self.verbose:
            timestamp = datetime.now().strftime("%H:%M:%S")
            print(f"[{timestamp}] [{level}] {message}")
    
    def load_skills(self):
        """Load skill modules dynamically."""
        skills_path = SKILLS_DIR
        sys.path.insert(0, str(skills_path))
        
        try:
            # Import skills
            import cross_domain_integrator
            self._cross_domain = cross_domain_integrator
            self.log("Loaded: Cross Domain Integrator")
        except ImportError as e:
            self.log(f"Failed to load Cross Domain Integrator: {e}", "WARN")
        
        try:
            import hitl_approval_handler
            self._hitl = hitl_approval_handler
            self.log("Loaded: HITL Approval Handler")
        except ImportError as e:
            self.log(f"Failed to load HITL Approval Handler: {e}", "WARN")
        
        try:
            import social_summary_generator
            self._social_summary = social_summary_generator
            self.log("Loaded: Social Summary Generator")
        except ImportError as e:
            self.log(f"Failed to load Social Summary Generator: {e}", "WARN")
        
        try:
            import twitter_post_generator
            self._twitter_generator = twitter_post_generator
            self.log("Loaded: Twitter Post Generator")
        except ImportError as e:
            self.log(f"Failed to load Twitter Post Generator: {e}", "WARN")
    
    def execute_step(self, step: TaskStep, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """
        Execute a single task step.
        
        Args:
            step: Task step to execute
            context: Current execution context
            
        Returns:
            Tuple of (success, updated_context)
        """
        self.log(f"Executing step: {step.value}")
        self.state["steps_executed"].append({
            "step": step.value,
            "timestamp": datetime.now().isoformat(),
            "iteration": self.current_iteration
        })
        
        # Log to audit
        audit_logger.log(
            action_type="execute_step",
            target=step.value,
            parameters={"context": context},
            result="in_progress"
        )
        
        try:
            if step == TaskStep.SCAN:
                return self._step_scan(context)
            elif step == TaskStep.CLASSIFY:
                return self._step_classify(context)
            elif step == TaskStep.ROUTE:
                return self._step_route(context)
            elif step == TaskStep.GENERATE_SUMMARY:
                return self._step_generate_summary(context)
            elif step == TaskStep.GENERATE_DRAFT:
                return self._step_generate_draft(context)
            elif step == TaskStep.REQUEST_APPROVAL:
                return self._step_request_approval(context)
            elif step == TaskStep.WAIT_APPROVAL:
                return self._step_wait_approval(context)
            elif step == TaskStep.EXECUTE_APPROVED:
                return self._step_execute_approved(context)
            elif step == TaskStep.PUBLISH:
                return self._step_publish(context)
            elif step == TaskStep.LOG_RESULT:
                return self._step_log_result(context)
            elif step == TaskStep.MOVE_TO_DONE:
                return self._step_move_to_done(context)
            else:
                self.log(f"Unknown step: {step}", "ERROR")
                return False, context
        except Exception as e:
            self.log(f"Step {step.value} failed: {e}", "ERROR")
            audit_logger.log_error(e, step.value, "execute_step")
            self.state["errors"].append({
                "step": step.value,
                "error": str(e),
                "traceback": traceback.format_exc()
            })
            return False, context
    
    def _step_scan(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Scan Needs_Actions for items to process."""
        self.log("Scanning Needs_Actions directory...")
        
        files = list(NEEDS_ACTIONS_DIR.glob("*.md"))
        context["scan_results"] = [f.name for f in files]
        context["items_to_process"] = len(files)
        self.state["items_pending"] = len(files)
        
        self.log(f"Found {len(files)} items to process")
        audit_logger.log(
            action_type="scan",
            actor=COMPONENT_NAME,
            target=str(NEEDS_ACTIONS_DIR),
            result="success",
            details={"items_found": len(files)}
        )
        
        return True, context
    
    def _step_classify(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Classify items using Cross Domain Integrator."""
        self.log("Classifying items...")
        
        if self._cross_domain:
            try:
                # Run classification
                results = self._cross_domain.process_needs_action()
                context["classification_results"] = results
                
                # Count by type
                personal = sum(1 for r in results if r.get('domain') == 'personal')
                business = sum(1 for r in results if r.get('domain') == 'business')
                
                context["personal_count"] = personal
                context["business_count"] = business
                
                self.log(f"Classified: {personal} personal, {business} business")
                self.state["items_processed"] += len(results)
                
                audit_logger.log(
                    action_type="classify",
                    actor=COMPONENT_NAME,
                    target="Needs_Actions",
                    result="success",
                    details={"personal": personal, "business": business}
                )
                
                return True, context
            except Exception as e:
                self.log(f"Classification failed: {e}", "ERROR")
                return False, context
        else:
            self.log("Cross Domain Integrator not available, skipping classification", "WARN")
            context["classification_results"] = []
            return True, context
    
    def _step_route(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Route items to appropriate destinations."""
        self.log("Routing items...")
        
        # Routing is handled by Cross Domain Integrator during classification
        # Check results
        results = context.get("classification_results", [])
        
        hitl_count = sum(1 for r in results if r.get('routed_to') == 'HITL')
        auto_count = sum(1 for r in results if r.get('routed_to') == 'Auto LinkedIn Poster')
        
        context["hitl_count"] = hitl_count
        context["auto_routed_count"] = auto_count
        
        self.log(f"Routed: {hitl_count} to HITL, {auto_count} to Auto")
        
        audit_logger.log(
            action_type="route",
            actor=COMPONENT_NAME,
            target="classified_items",
            result="success",
            details={"hitl": hitl_count, "auto": auto_count}
        )
        
        return True, context
    
    def _step_generate_summary(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Generate summaries for social media items."""
        self.log("Generating summaries...")
        
        if self._social_summary:
            try:
                results = self._social_summary.process_social_messages()
                context["summary_results"] = results
                self.log(f"Generated {len(results)} summaries")
                
                audit_logger.log(
                    action_type="generate_summary",
                    actor=COMPONENT_NAME,
                    target="social_messages",
                    result="success",
                    details={"count": len(results)}
                )
                
                return True, context
            except Exception as e:
                self.log(f"Summary generation failed: {e}", "ERROR")
                return False, context
        else:
            self.log("Social Summary Generator not available", "WARN")
            return True, context
    
    def _step_generate_draft(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Generate drafts for Twitter items."""
        self.log("Generating drafts...")
        
        if self._twitter_generator:
            try:
                results = self._twitter_generator.process_twitter_messages()
                context["draft_results"] = results
                self.log(f"Generated {len(results)} drafts")
                
                audit_logger.log(
                    action_type="generate_draft",
                    actor=COMPONENT_NAME,
                    target="twitter_messages",
                    result="success",
                    details={"count": len(results)}
                )
                
                return True, context
            except Exception as e:
                self.log(f"Draft generation failed: {e}", "ERROR")
                return False, context
        else:
            self.log("Twitter Post Generator not available", "WARN")
            return True, context
    
    def _step_request_approval(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Request approval for items in Pending_Approval."""
        self.log("Checking pending approvals...")
        
        pending = list(PENDING_APPROVAL_DIR.glob("*.md"))
        context["pending_approval_count"] = len(pending)
        
        self.log(f"{len(pending)} items awaiting approval")
        
        if len(pending) > 0:
            self.task_status = TaskStatus.WAITING_APPROVAL
            self.log("Waiting for human approval...", "INFO")
            return True, context
        else:
            self.log("No pending approvals", "INFO")
            return True, context
    
    def _step_wait_approval(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Wait for approval (non-blocking check)."""
        pending = list(PENDING_APPROVAL_DIR.glob("*.md"))
        approved = list(APPROVED_DIR.glob("*.md"))
        
        # Check if any new approvals
        new_approved = [f for f in approved if f not in context.get("previously_approved", [])]
        
        if new_approved:
            self.log(f"{len(new_approved)} items approved!", "SUCCESS")
            context["newly_approved"] = new_approved
            self.state["items_approved"] += len(new_approved)
            context["previously_approved"] = approved
            self.task_status = TaskStatus.IN_PROGRESS
            return True, context
        elif len(pending) > 0:
            self.log(f"Still waiting for approval ({len(pending)} pending)...", "INFO")
            return True, context  # Continue waiting
        else:
            self.log("No pending approvals, continuing", "INFO")
            return True, context
    
    def _step_execute_approved(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Execute approved items via HITL handler."""
        self.log("Executing approved items...")
        
        if self._hitl:
            try:
                results = self._hitl.process_all()
                context["hitl_results"] = results
                self.log(f"Executed approved items")
                
                audit_logger.log(
                    action_type="execute_approved",
                    actor=COMPONENT_NAME,
                    target="approved_items",
                    result="success"
                )
                
                return True, context
            except Exception as e:
                self.log(f"Execution failed: {e}", "ERROR")
                return False, context
        else:
            self.log("HITL Handler not available", "WARN")
            return True, context
    
    def _step_publish(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Publish completed content (move to Done)."""
        self.log("Publishing completed content...")
        
        # Move approved items to Done
        approved = list(APPROVED_DIR.glob("*.md"))
        moved = 0
        
        for file in approved:
            try:
                dest = DONE_DIR / file.name
                file.rename(dest)
                moved += 1
            except Exception as e:
                self.log(f"Failed to move {file.name}: {e}", "WARN")
        
        self.log(f"Moved {moved} items to Done")
        self.state["items_completed"] += moved
        
        audit_logger.log(
            action_type="publish",
            actor=COMPONENT_NAME,
            target="approved_items",
            result="success",
            details={"moved": moved}
        )
        
        return True, context
    
    def _step_log_result(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Log final results."""
        self.log("Logging results...")
        
        # Create session log
        log_entry = {
            "session_id": self.session_id,
            "timestamp": datetime.now().isoformat(),
            "iterations": self.current_iteration,
            "status": self.task_status.value,
            "state": self.state,
            "context_summary": {
                "items_processed": context.get("items_to_process", 0),
                "personal": context.get("personal_count", 0),
                "business": context.get("business_count", 0),
                "approved": self.state["items_approved"],
                "completed": self.state["items_completed"]
            }
        }
        
        # Save to logs
        log_file = LOGS_DIR / f"ralph_session_{self.session_id}.json"
        with open(log_file, "w") as f:
            json.dump(log_entry, f, indent=2)
        
        self.log(f"Session log saved: {log_file}")
        
        audit_logger.log(
            action_type="log_result",
            actor=COMPONENT_NAME,
            target=str(log_file),
            result="success",
            details=log_entry
        )
        
        return True, context
    
    def _step_move_to_done(self, context: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        """Move processed files to Done."""
        self.log("Moving processed files to Done...")
        
        # This is handled by publish step
        # Additional cleanup can be done here
        
        return True, context
    
    def should_continue(self, context: Dict[str, Any]) -> bool:
        """Determine if loop should continue."""
        # Check max iterations
        if self.current_iteration >= self.max_iterations:
            self.log(f"Max iterations ({self.max_iterations}) reached", "WARN")
            self.task_status = TaskStatus.MAX_ITERATIONS
            return False
        
        # Check if task is complete
        pending = list(NEEDS_ACTIONS_DIR.glob("*.md"))
        pending_approval = list(PENDING_APPROVAL_DIR.glob("*.md"))
        
        if len(pending) == 0 and len(pending_approval) == 0:
            self.log("All items processed", "SUCCESS")
            self.task_status = TaskStatus.COMPLETED
            return False
        
        # Check for errors
        if len(self.state["errors"]) > self.max_iterations // 2:
            self.log("Too many errors, stopping", "ERROR")
            self.task_status = TaskStatus.FAILED
            return False
        
        return True
    
    def execute(self, task_description: str) -> Dict[str, Any]:
        """
        Execute multi-step task.
        
        Args:
            task_description: Description of task to execute
            
        Returns:
            Execution result dictionary
        """
        self.log(f"Starting Ralph Wiggum Loop Runner")
        self.log(f"Task: {task_description}")
        self.log(f"Max iterations: {self.max_iterations}")
        print("=" * 60)
        
        # Log start
        audit_logger.log_start(
            action_type="execute_multi_step",
            target=task_description,
            parameters={"max_iterations": self.max_iterations}
        )
        
        self.state["start_time"] = datetime.now().isoformat()
        self.task_status = TaskStatus.IN_PROGRESS
        
        # Load skills
        self.load_skills()
        print()
        
        # Define workflow steps
        workflow = [
            TaskStep.SCAN,
            TaskStep.CLASSIFY,
            TaskStep.ROUTE,
            TaskStep.GENERATE_SUMMARY,
            TaskStep.GENERATE_DRAFT,
            TaskStep.REQUEST_APPROVAL,
            TaskStep.WAIT_APPROVAL,
            TaskStep.EXECUTE_APPROVED,
            TaskStep.PUBLISH,
            TaskStep.LOG_RESULT,
            TaskStep.MOVE_TO_DONE
        ]
        
        context = {
            "task_description": task_description,
            "workflow": [s.value for s in workflow]
        }
        
        # Main loop
        step_index = 0
        
        while self.should_continue(context):
            self.current_iteration += 1
            self.log(f"\n{'='*60}")
            self.log(f"Iteration {self.current_iteration}/{self.max_iterations}")
            self.log(f"{'='*60}")
            
            # Get current step (cycle through workflow)
            current_step = workflow[step_index % len(workflow)]
            step_index += 1
            
            # Execute step
            success, context = self.execute_step(current_step, context)
            
            if not success:
                self.log(f"Step {current_step.value} failed", "ERROR")
                # Continue to next step anyway (graceful degradation)
            
            # Small delay to prevent tight loop
            time.sleep(0.5)
        
        # Finalize
        self.state["end_time"] = datetime.now().isoformat()
        duration = (datetime.now() - datetime.fromisoformat(self.state["start_time"])).total_seconds()
        
        # Log completion
        audit_logger.log_end(
            result=self.task_status.value,
            details={
                "iterations": self.current_iteration,
                "duration_seconds": round(duration, 2),
                "items_processed": self.state["items_processed"],
                "items_completed": self.state["items_completed"]
            }
        )
        
        # Print summary
        print()
        print("=" * 60)
        if self.task_status == TaskStatus.COMPLETED:
            self.log("TASK_COMPLETE", "SUCCESS")
        else:
            self.log(f"Task ended: {self.task_status.value}", "INFO")
        
        self.log(f"Iterations: {self.current_iteration}")
        self.log(f"Items processed: {self.state['items_processed']}")
        self.log(f"Items completed: {self.state['items_completed']}")
        self.log(f"Errors: {len(self.state['errors'])}")
        self.log(f"Duration: {duration:.2f}s")
        print("=" * 60)
        
        return {
            "status": self.task_status.value,
            "iterations": self.current_iteration,
            "state": self.state,
            "context": context
        }


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Ralph Wiggum Loop Runner - Gold Tier Multi-Step Task Execution"
    )
    parser.add_argument(
        "task",
        type=str,
        help="Task description (e.g., 'Process multi-step task in Needs_Action')"
    )
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=20,
        help="Maximum number of iterations (default: 20)"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output"
    )
    
    args = parser.parse_args()
    
    # Create runner
    runner = RalphLoopRunner(
        max_iterations=args.max_iterations,
        verbose=not args.quiet
    )
    
    # Execute task
    result = runner.execute(args.task)
    
    # Exit code based on result
    if result["status"] == "completed":
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
