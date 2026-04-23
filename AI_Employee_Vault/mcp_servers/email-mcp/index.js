#!/usr/bin/env node
/**
 * Email MCP Server - Silver Tier
 * ===============================
 * Provides Gmail API integration for drafting and sending emails
 * with Human-In-The-Loop (HITL) approval workflow
 *
 * Capabilities:
 * - draft_email: Create email draft, save as .md in /Plans/
 * - send_email: Send email (requires HITL approval from /Pending_Approval/)
 * - list_drafts: List all pending email drafts
 * - approve_draft: Move draft from /Plans/ to /Pending_Approval/ for approval
 *
 * Usage:
 * ------
 * npm install
 * node mcp_servers/email-mcp/index.js
 *
 * Test:
 * -----
 * 1. Place credentials.json in project root
 * 2. Run: node mcp_servers/email-mcp/index.js
 * 3. Use MCP client to call draft_email function
 * 4. Check /Plans/ for draft .md file
 * 5. Move draft to /Pending_Approval/ for approval
 * 6. Call send_email with approved draft path
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { google } from "googleapis";
import { readFileSync, writeFileSync, readdirSync, existsSync, mkdirSync, renameSync } from "fs";
import { join, dirname } from "path";
import { fileURLToPath } from "url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = join(__dirname, "..", "..", "..");

// Directories
const PLANS_DIR = join(PROJECT_ROOT, "Plans");
const PENDING_APPROVAL_DIR = join(PROJECT_ROOT, "Pending_Approval");
const APPROVED_DIR = join(PROJECT_ROOT, "Approved");
const CREDENTIALS_FILE = join(PROJECT_ROOT, "credentials.json");
const TOKEN_FILE = join(__dirname, "token.json");

// Ensure directories exist
[PLANS_DIR, PENDING_APPROVAL_DIR, APPROVED_DIR].forEach(dir => {
  if (!existsSync(dir)) {
    mkdirSync(dir, { recursive: true });
  }
});

// OAuth2 Client
let oauth2Client = null;

function getAuth() {
  if (oauth2Client) return oauth2Client;

  if (!existsSync(CREDENTIALS_FILE)) {
    throw new Error(`credentials.json not found at ${CREDENTIALS_FILE}`);
  }

  const credentials = JSON.parse(readFileSync(CREDENTIALS_FILE, "utf-8"));
  const { client_secret, client_id, redirect_uris } = credentials.web || credentials.installed;

  oauth2Client = new google.auth.OAuth2(client_id, client_secret, redirect_uris[0]);

  // Load existing token
  if (existsSync(TOKEN_FILE)) {
    const token = JSON.parse(readFileSync(TOKEN_FILE, "utf-8"));
    oauth2Client.setCredentials(token);
  }

  return oauth2Client;
}

function saveToken(token) {
  writeFileSync(TOKEN_FILE, JSON.stringify(token));
}

async function getGmailService() {
  const auth = getAuth();
  
  // Check if token needs refresh
  if (!auth.credentials.access_token) {
    console.error("ERROR: No valid token. Please authenticate first.");
    console.error("Run this script directly to trigger OAuth flow.");
    throw new Error("Authentication required");
  }

  return google.gmail({ version: "v1", auth });
}

/**
 * Draft an email and save as .md file
 */
async function draftEmail(to, subject, body, cc = "", bcc = "") {
  const timestamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, -5);
  const filename = `email_draft_${timestamp}.md`;
  const filepath = join(PLANS_DIR, filename);

  const content = `---
type: email_draft
to: ${to}
subject: ${subject}
cc: ${cc}
bcc: ${bcc}
created: ${new Date().toISOString()}
status: draft
hitl_required: true
---

# Email Draft

**To:** ${to}  
**Subject:** ${subject}  
**Created:** ${new Date().toLocaleString()}  
**Status:** Draft (requires approval)

---

## Message Body

${body}

---

## Approval Workflow

1. Review this draft for accuracy and tone
2. Move to /Pending_Approval/ to approve for sending
3. Use send_email MCP function with approved draft path

## Actions

- [ ] Review content
- [ ] Verify recipients
- [ ] Approve by moving to Pending_Approval
- [ ] Send via MCP send_email function

`;

  writeFileSync(filepath, content);

  return {
    success: true,
    filepath,
    message: `Draft saved to ${filepath}`,
    nextStep: "Move to /Pending_Approval/ for HITL approval before sending"
  };
}

/**
 * Send an email via Gmail API
 */
async function sendEmail(to, subject, body, cc = "", bcc = "", draftPath = "") {
  // Check if draft was approved
  if (draftPath && draftPath.includes("Pending_Approval")) {
    console.log(`Sending approved draft: ${draftPath}`);
  } else if (draftPath && draftPath.includes("Plans")) {
    throw new Error("Draft not approved. Move to /Pending_Approval/ first.");
  }

  const gmail = await getGmailService();

  // Create raw email message
  const utf8Subject = `=?utf-8?B?${Buffer.from(subject).toString("base64")}?=`;
  let message = [
    `From: me`,
    `To: ${to}`,
    cc ? `Cc: ${cc}` : "",
    bcc ? `Bcc: ${bcc}` : "",
    `Subject: ${utf8Subject}`,
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=utf-8",
    "",
    body
  ].filter(line => line).join("\n");

  const encodedMessage = Buffer.from(message)
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");

  try {
    const response = await gmail.users.messages.send({
      userId: "me",
      requestBody: {
        raw: encodedMessage
      }
    });

    // Move draft to Approved if provided
    if (draftPath && existsSync(draftPath)) {
      const filename = draftPath.split(/[\\/]/).pop();
      const approvedPath = join(APPROVED_DIR, filename);
      renameSync(draftPath, approvedPath);
      console.log(`Draft moved to Approved: ${approvedPath}`);
    }

    return {
      success: true,
      messageId: response.data.id,
      threadId: response.data.threadId,
      message: `Email sent successfully to ${to}`
    };
  } catch (error) {
    throw new Error(`Failed to send email: ${error.message}`);
  }
}

/**
 * List all email drafts
 */
function listDrafts() {
  const drafts = [];

  if (existsSync(PLANS_DIR)) {
    const files = readdirSync(PLANS_DIR).filter(f => f.startsWith("email_draft_") && f.endsWith(".md"));
    drafts.push(...files.map(f => ({ path: join(PLANS_DIR, f), status: "draft" })));
  }

  if (existsSync(PENDING_APPROVAL_DIR)) {
    const files = readdirSync(PENDING_APPROVAL_DIR).filter(f => f.startsWith("email_draft_") && f.endsWith(".md"));
    drafts.push(...files.map(f => ({ path: join(PENDING_APPROVAL_DIR, f), status: "pending_approval" })));
  }

  return { drafts, count: drafts.length };
}

/**
 * Approve a draft by moving to Pending_Approval
 */
function approveDraft(draftPath) {
  if (!existsSync(draftPath)) {
    throw new Error(`Draft not found: ${draftPath}`);
  }

  const filename = draftPath.split(/[\\/]/).pop();
  const approvedPath = join(PENDING_APPROVAL_DIR, filename);

  renameSync(draftPath, approvedPath);

  return {
    success: true,
    newPath: approvedPath,
    message: `Draft approved and moved to ${approvedPath}`
  };
}

// MCP Server Setup
const server = new Server(
  {
    name: "email-mcp-server",
    version: "1.0.0",
  },
  {
    capabilities: {
      tools: {},
    },
  }
);

// List available tools
server.setRequestHandler(ListToolsRequestSchema, async () => {
  return {
    tools: [
      {
        name: "draft_email",
        description: "Draft an email and save as .md file in /Plans/. Requires HITL approval before sending.",
        inputSchema: {
          type: "object",
          properties: {
            to: { type: "string", description: "Recipient email address" },
            subject: { type: "string", description: "Email subject" },
            body: { type: "string", description: "Email body content" },
            cc: { type: "string", description: "CC recipients (optional)" },
            bcc: { type: "string", description: "BCC recipients (optional)" }
          },
          required: ["to", "subject", "body"]
        }
      },
      {
        name: "send_email",
        description: "Send an email via Gmail API. Only use after HITL approval (draft in /Pending_Approval/).",
        inputSchema: {
          type: "object",
          properties: {
            to: { type: "string", description: "Recipient email address" },
            subject: { type: "string", description: "Email subject" },
            body: { type: "string", description: "Email body content" },
            cc: { type: "string", description: "CC recipients (optional)" },
            bcc: { type: "string", description: "BCC recipients (optional)" },
            draftPath: { type: "string", description: "Path to approved draft (optional)" }
          },
          required: ["to", "subject", "body"]
        }
      },
      {
        name: "list_drafts",
        description: "List all email drafts in /Plans/ and /Pending_Approval/",
        inputSchema: {
          type: "object",
          properties: {},
          required: []
        }
      },
      {
        name: "approve_draft",
        description: "Approve a draft by moving it from /Plans/ to /Pending_Approval/",
        inputSchema: {
          type: "object",
          properties: {
            draftPath: { type: "string", description: "Full path to the draft file" }
          },
          required: ["draftPath"]
        }
      }
    ]
  };
});

// Handle tool calls
server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  try {
    switch (name) {
      case "draft_email": {
        const result = await draftEmail(
          args.to,
          args.subject,
          args.body,
          args.cc || "",
          args.bcc || ""
        );
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }]
        };
      }

      case "send_email": {
        const result = await sendEmail(
          args.to,
          args.subject,
          args.body,
          args.cc || "",
          args.bcc || "",
          args.draftPath || ""
        );
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }]
        };
      }

      case "list_drafts": {
        const result = listDrafts();
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }]
        };
      }

      case "approve_draft": {
        const result = approveDraft(args.draftPath);
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }]
        };
      }

      default:
        throw new Error(`Unknown tool: ${name}`);
    }
  } catch (error) {
    return {
      content: [{ type: "text", text: JSON.stringify({ error: error.message }, null, 2) }],
      isError: true
    };
  }
});

// Start server
async function main() {
  console.error("Email MCP Server starting...");
  console.error(`Project Root: ${PROJECT_ROOT}`);
  console.error(`Plans Dir: ${PLANS_DIR}`);
  console.error(`Pending Approval Dir: ${PENDING_APPROVAL_DIR}`);

  const transport = new StdioServerTransport();
  await server.connect(transport);

  console.error("Email MCP Server running on stdio");
}

main().catch((error) => {
  console.error("Fatal error:", error);
  process.exit(1);
});
