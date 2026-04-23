# Email MCP Server

**Tier:** Silver  
**Purpose:** Gmail API integration for drafting and sending emails with HITL approval

---

## Capabilities

| Function | Description | HITL Required |
|----------|-------------|---------------|
| `draft_email` | Create email draft, save as .md in /Plans/ | Yes |
| `send_email` | Send email via Gmail API | Yes (approval first) |
| `list_drafts` | List all pending drafts | No |
| `approve_draft` | Move draft to Pending_Approval | No |

---

## Installation

```bash
cd mcp_servers/email-mcp
npm install
```

---

## Run Command

```bash
node mcp_servers/email-mcp/index.js
```

---

## Configuration

1. Download `credentials.json` from Google Cloud Console
2. Place in project root: `AI_Employee_Vault/credentials.json`
3. First run will generate `token.json` for OAuth

---

## Usage Examples

### Draft an Email

```javascript
// Via MCP client
{
  "name": "draft_email",
  "arguments": {
    "to": "client@example.com",
    "subject": "Project Proposal",
    "body": "Dear Client,\n\nWe are excited to offer our services...\n\nBest regards"
  }
}
```

### Approve Draft

```javascript
{
  "name": "approve_draft",
  "arguments": {
    "draftPath": "C:\\Users\\...\\Plans\\email_draft_2024-01-01.md"
  }
}
```

### Send Email

```javascript
{
  "name": "send_email",
  "arguments": {
    "to": "client@example.com",
    "subject": "Project Proposal",
    "body": "Dear Client,\n\nWe are excited to offer our services...",
    "draftPath": "C:\\Users\\...\\Pending_Approval\\email_draft_2024-01-01.md"
  }
}
```

---

## Test Instructions

### Test Draft Function

1. Run server: `node mcp_servers/email-mcp/index.js`
2. Call `draft_email` with test data
3. Check `/Plans/` for generated `.md` file
4. Verify YAML frontmatter and content

### Test Send Function

1. Create a draft (above)
2. Approve draft: move to `/Pending_Approval/`
3. Call `send_email` with draft path
4. Check Gmail Sent folder
5. Verify draft moved to `/Approved/`

---

## HITL Workflow

```
[Draft Created] → /Plans/
       ↓
[Human Review] → approve_draft()
       ↓
[Approved] → /Pending_Approval/
       ↓
[Send Email] → send_email()
       ↓
[Sent] → /Approved/
```

---

## Files

| File | Path |
|------|------|
| Server | `mcp_servers/email-mcp/index.js` |
| Package | `mcp_servers/email-mcp/package.json` |
| Config | `mcp.json` (root) |
