# Social Summary Generator Skill

**Tier:** Gold
**Purpose:** Generate intelligent summaries and draft responses for Facebook/Instagram messages detected in /Needs_Action

---

## How It Works

1. **Scan:** Monitors `/Needs_Action` for Facebook/Instagram message files
2. **Analyze:** Extracts key information from social media messages
3. **Summarize:** Creates concise summary of message content
4. **Draft Response:** For sales leads, auto-drafts professional responses
5. **Save:** Stores drafts in `/Plans/facebook_draft_[date].md`
6. **Route:** Sends to HITL for approval before sending

---

## Detection Patterns

| Platform | File Pattern | Type |
|----------|-------------|------|
| Facebook | `facebook_*.md` | Messenger, Page Messages |
| Instagram | `instagram_*.md` | Direct Messages |

---

## Classification Rules

| Keywords | Type | Action |
|----------|------|--------|
| sales, client, project, business | Sales Lead | Draft response + LinkedIn post |
| partnership, opportunity | Business Inquiry | Draft response |
| urgent, asap, immediate | High Priority | Flag for immediate review |
| Other | General Message | Summary only |

---

## Usage

### Command
```
@Social Summary Generator process Needs_Action
```

### Or run directly:
```bash
python Skills/social_summary_generator.py
```

### With PM2 (continuous monitoring):
```bash
pm2 start Skills/social_summary_generator.py --name "social_summary" --interpreter python
```

---

## Output Format

### Draft File (`/Plans/facebook_draft_[date].md`)

```markdown
---
type: social_response_draft
platform: facebook | instagram
original_file: [filename]
lead_type: sales | inquiry | general
priority: high | medium | normal
status: pending_approval
created: [ISO timestamp]
---

# Social Media Response Draft

## Message Summary

[Concise summary of incoming message]

## Key Points

- Point 1
- Point 2
- Point 3

## Suggested Response

[Professional draft response]

## Suggested LinkedIn Post (if sales lead)

[Auto-generated post for LinkedIn]

---

## Actions

- [ ] Review and edit response
- [ ] Move to /Pending_Approval/ for HITL
- [ ] On approval, send via platform
```

---

## Integration Points

| Skill | Integration |
|-------|-------------|
| Cross Domain Integrator | Receives classified social messages |
| HITL Approval Handler | Drafts require approval before sending |
| Auto LinkedIn Poster | Sales leads trigger LinkedIn post drafts |

---

## Workflow

```
[Facebook/Instagram Watcher] → /Needs_Actions/
         ↓
[Social Summary Generator]
         ↓
    ┌────┴────┐
    ↓         ↓
[Summary]  [Sales Lead?]
              ↓
         [Draft Response]
              ↓
         [LinkedIn Post Draft]
              ↓
         [/Plans/] → [HITL Approval]
```

---

## Response Templates

### Sales Lead Response
```
Hi [Name],

Thank you for reaching out regarding [topic]. I'd be happy to discuss how we can help with [their need].

Would you be available for a quick call this week to explore this opportunity further?

Best regards,
[Your Name]
```

### Partnership Inquiry Response
```
Hi [Name],

Thanks for your interest in a potential partnership. This sounds like an exciting opportunity!

Could you share more details about what you have in mind? I'd love to learn more about how we might work together.

Looking forward to hearing from you.

Best regards,
[Your Name]
```

---

## Test Instructions

1. **Create test message file:**
   - Create `/Needs_Actions/facebook_test_message.md`
   - Add content with sales-related keywords

2. **Run skill:**
   ```bash
   python Skills/social_summary_generator.py
   ```

3. **Verify output:**
   - Check `/Plans/facebook_draft_[date].md` for generated draft
   - Verify summary and response are appropriate

4. **Test with real message:**
   - Send yourself a Facebook message with "sales project" 
   - Wait for Facebook Watcher to save it (60s)
   - Run Social Summary Generator
   - Review generated draft

---

## Files

| File | Path |
|------|------|
| Skill Doc | `Skills/social_summary_generator.md` |
| Script | `Skills/social_summary_generator.py` |

---

## Example Usage

```
@Social Summary Generator process Needs_Action
```

This will:
1. Scan `/Needs_Actions` for Facebook/Instagram files
2. Generate summaries for each message
3. Draft responses for sales leads
4. Save drafts to `/Plans/facebook_draft_[date].md`
5. Log actions to `/Logs/social_summary_[date].md`
