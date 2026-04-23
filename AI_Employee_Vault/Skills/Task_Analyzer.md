# Task Analyzer Skill

## Purpose
- Analyze files in /Needs_Action
- Identify type (file drop, etc.)
- Create simple action plan in Plan.md
- Check if approval needed (e.g., payments or sensitive info)
- Write to /Pending_Approval if sensitive
- Use Ralph Wiggum loop if multi-step task

## Instructions
1. Scan /Needs_Action folder for new files
2. Analyze each file to identify its type and requirements
3. Determine if the task requires approval (especially for payments or sensitive information)
4. If sensitive/approval needed, move to /Pending_Approval folder
5. If not sensitive, create a simple action plan in Plan.md in the /Plans folder
6. For multi-step tasks, implement the "Ralph Wiggum loop" (simple iteration until complete)
7. Reference Company_Handbook.md rules before taking any action

## Rules to Follow
- Always be polite in replies (from Company Handbook)
- Flag payments > $500 for approval (from Company Handbook)

## Ralph Wiggum Loop
For multi-step tasks, repeat the following until task is complete:
- Assess current state
- Take next logical step
- Check if complete
- Repeat if not complete

## Example Usage
@Task Analyzer analyze Needs_Action