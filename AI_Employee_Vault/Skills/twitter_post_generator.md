# Twitter Post Generator Skill

**Tier:** Gold
**Purpose:** Generate intelligent summaries and draft tweet responses for Twitter (X) messages detected in /Needs_Action

---

## How It Works

1. **Scan:** Monitors `/Needs_Action` for Twitter message files (DMs, mentions)
2. **Analyze:** Extracts key information from Twitter content
3. **Summarize:** Creates concise summary of tweet/DM content
4. **Draft Response:** For sales leads, auto-drafts tweet responses
5. **Save:** Stores drafts in `/Plans/twitter_draft_[date].md`
6. **Route:** Sends to HITL for approval before posting/sending

---

## Detection Patterns

| Platform | File Pattern | Type |
|----------|-------------|------|
| Twitter DM | `twitter_dm_*.md` | Direct Messages |
| Twitter Mention | `twitter_mention_*.md` | Replies, Mentions |

---

## Classification Rules

| Keywords | Type | Action |
|----------|------|--------|
| sales, client, project, business | Sales Lead | Draft response + tweet thread |
| partnership, opportunity, collaboration | Business Inquiry | Draft response |
| hiring, job, career | Opportunity | Draft response |
| urgent, asap, immediate | High Priority | Flag for immediate review |
| Other | General Mention | Summary only |

---

## Usage

### Command
```
@Twitter Post Generator process Needs_Action
```

### Or run directly:
```bash
python Skills/twitter_post_generator.py
```

### With PM2 (continuous monitoring):
```bash
pm2 start Skills/twitter_post_generator.py --name "twitter_generator" --interpreter python
```

---

## Output Format

### Draft File (`/Plans/twitter_draft_[date].md`)

```markdown
---
type: twitter_response_draft
platform: twitter
original_file: [filename]
lead_type: sales | inquiry | mention | general
priority: high | medium | normal
status: pending_approval
created: [ISO timestamp]
---

# Twitter Response Draft

## Message Summary

[Concise summary of incoming tweet/DM]

## Key Points

- Point 1
- Point 2
- Point 3

## Suggested Response (DM)

[Professional draft DM response]

## Suggested Tweet Reply (Public)

[Draft tweet reply - under 280 chars]

## Suggested Tweet Thread (if sales lead)

[Tweet thread for detailed response]

---

## Actions

- [ ] Review and edit response
- [ ] Move to /Pending_Approval/ for HITL
- [ ] On approval, send via Twitter
```

---

## Integration Points

| Skill | Integration |
|-------|-------------|
| Cross Domain Integrator | Receives classified Twitter messages |
| HITL Approval Handler | Drafts require approval before sending |
| Auto LinkedIn Poster | Cross-post business content to LinkedIn |

---

## Workflow

```
[Twitter Watcher] → /Needs_Actions/
       ↓
[Twitter Post Generator]
       ↓
   ┌───┴────┐
   ↓        ↓
[Summary]  [Sales Lead?]
             ↓
        [Draft Response]
             ↓
        [Tweet Thread Draft]
             ↓
        [/Plans/] → [HITL Approval]
```

---

## Response Templates

### Sales Lead DM Response
```
Hi [Name]! Thanks for reaching out about [topic]. 
I'd love to discuss how we can help with your project. 

DM me your email or let's schedule a quick call this week!

#BusinessGrowth
```

### Partnership Mention Response
```
@[username] This sounds like an exciting opportunity! 
I'd love to explore potential collaboration. 

Let's connect via DM to discuss further. 🚀
```

### General Engagement Response
```
@[username] Thanks for the mention! Appreciate you 
sharing this with your network. 🙌
```

---

## Tweet Best Practices

| Element | Guideline |
|---------|-----------|
| Length | Keep under 280 characters |
| Hashtags | 2-3 relevant hashtags max |
| Mentions | Use @username for engagement |
| Tone | Professional yet conversational |
| Emojis | Use sparingly (1-2 max) |
| Thread | Break long content into 2-4 tweets |

---

## Test Instructions

1. **Create test Twitter file:**
   - Create `/Needs_Actions/twitter_test_dm.md`
   - Add content with sales-related keywords

2. **Run skill:**
   ```bash
   python Skills/twitter_post_generator.py
   ```

3. **Verify output:**
   - Check `/Plans/twitter_draft_[date].md` for generated draft
   - Verify summary and response are appropriate

4. **Test with real Twitter activity:**
   - Send yourself a Twitter DM with "sales project"
   - Wait for Twitter Watcher to save it (60s)
   - Run Twitter Post Generator
   - Review generated draft

---

## Files

| File | Path |
|------|------|
| Skill Doc | `Skills/twitter_post_generator.md` |
| Script | `Skills/twitter_post_generator.py` |

---

## Example Usage

```
@Twitter Post Generator process Needs_Action
```

This will:
1. Scan `/Needs_Actions` for Twitter files
2. Generate summaries for each DM/mention
3. Draft responses for sales leads
4. Save drafts to `/Plans/twitter_draft_[date].md`
5. Log actions to `/Logs/twitter_generator_[date].md`
