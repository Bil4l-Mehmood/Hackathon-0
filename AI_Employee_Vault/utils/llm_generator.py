#!/usr/bin/env python3
"""
LLM Content Generator - Platinum Tier
======================================
AI-powered content generation for the AI Employee Vault.

Generates natural language content using:
- OpenAI (GPT-4/GPT-3.5) - preferred
- Google Gemini - fallback
- Template-based - offline fallback

Features:
- LinkedIn post generation from business leads
- Email response drafting
- Twitter/X post generation
- WhatsApp response generation
- Tone customization (professional, friendly, formal)
- Company Handbook rule compliance
- Content length control
- HITL approval workflow integration

Setup:
------
1. Get API key from OpenAI or Google AI Studio
2. Set environment variable:
   - OPENAI_API_KEY=your_key (preferred)
   - Or GOOGLE_API_KEY=your_key (fallback)
3. Or configure in config.json

Usage:
------
from utils.llm_generator import LLMGenerator

gen = LLMGenerator()

# Generate LinkedIn post
post = gen.generate_linkedin_post(
    lead_content="Client interested in web development, budget $5000",
    tone="professional"
)

# Generate email response
email = gen.generate_email_response(
    original_email="Hi, I need a quote for...",
    response_type="sales_reply",
    tone="friendly"
)

# Generate tweet
tweet = gen.generate_tweet(
    topic="New product launch",
    tone="excited"
)

# Generate WhatsApp response
response = gen.generate_whatsapp_response(
    message="Hey, are you available for a project?",
    response_type="positive"
)

CLI:
----
python utils/llm_generator.py generate linkedin --lead "Client needs website" --tone professional
python utils/llm_generator.py generate email --original "Need a quote" --type sales_reply
"""

import os
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List
from enum import Enum

# Try to import API clients
try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_FILE = PROJECT_ROOT / "llm_config.json"
COMPANY_HANDBOOK = PROJECT_ROOT / "Company_Handbook.md"

# Default configuration
DEFAULT_CONFIG = {
    "provider": "auto",  # "openai", "gemini", "template", "auto"
    "openai_model": "gpt-3.5-turbo",
    "gemini_model": "gemini-pro",
    "max_tokens": 500,
    "temperature": 0.7,
    "default_tone": "professional"
}


class Tone(Enum):
    """Content tone options."""
    PROFESSIONAL = "professional"
    FRIENDLY = "friendly"
    FORMAL = "formal"
    CASUAL = "casual"
    EXCITED = "excited"


class ResponseType(Enum):
    """Email response types."""
    SALES_REPLY = "sales_reply"
    GENERAL_REPLY = "general_reply"
    FOLLOW_UP = "follow_up"
    DECLINE = "decline"
    MEETING_REQUEST = "meeting_request"


def load_company_rules() -> str:
    """Load company handbook rules for content generation."""
    if COMPANY_HANDBOOK.exists():
        try:
            with open(COMPANY_HANDBOOK, "r") as f:
                content = f.read()
            # Extract rules section
            rules_match = re.search(r'##?\s*Rules\s*\n(.*?)(?:\n##|\Z)', content, re.DOTALL)
            if rules_match:
                return rules_match.group(1).strip()
        except:
            pass
    return "Always be polite and professional in all communications."


class LLMGenerator:
    """LLM-powered content generator."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = {**DEFAULT_CONFIG, **(config or {})}
        self._load_config()
        self._init_clients()
        self.company_rules = load_company_rules()

    def _load_config(self):
        """Load config from file if available."""
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r") as f:
                    file_config = json.load(f)
                self.config = {**DEFAULT_CONFIG, **file_config}
            except:
                pass

    def _init_clients(self):
        """Initialize API clients."""
        self.openai_client = None
        self.gemini_model = None

        # Determine provider
        provider = self.config.get("provider", "auto")

        # Try OpenAI first
        if provider in ("openai", "auto"):
            api_key = os.environ.get("OPENAI_API_KEY") or self.config.get("openai_api_key")
            if api_key and OPENAI_AVAILABLE:
                try:
                    self.openai_client = OpenAI(api_key=api_key)
                    if provider == "openai":
                        print("[LLM] Using OpenAI")
                except Exception as e:
                    print(f"[LLM] OpenAI init failed: {e}")

        # Try Gemini
        if provider in ("gemini", "auto") and not self.openai_client:
            api_key = os.environ.get("GOOGLE_API_KEY") or self.config.get("google_api_key")
            if api_key and GEMINI_AVAILABLE:
                try:
                    genai.configure(api_key=api_key)
                    model_name = self.config.get("gemini_model", "gemini-pro")
                    self.gemini_model = genai.GenerativeModel(model_name)
                    print("[LLM] Using Google Gemini")
                except Exception as e:
                    print(f"[LLM] Gemini init failed: {e}")

        if not self.openai_client and not self.gemini_model:
            print("[LLM] No API keys configured. Using template-based generation.")
            print("       Set OPENAI_API_KEY or GOOGLE_API_KEY environment variable.")

    def _call_openai(self, prompt: str, system_prompt: str) -> str:
        """Call OpenAI API."""
        if not self.openai_client:
            return None

        try:
            response = self.openai_client.chat.completions.create(
                model=self.config.get("openai_model", "gpt-3.5-turbo"),
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=self.config.get("max_tokens", 500),
                temperature=self.config.get("temperature", 0.7)
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"[LLM] OpenAI error: {e}")
            return None

    def _call_gemini(self, prompt: str, system_prompt: str) -> str:
        """Call Gemini API."""
        if not self.gemini_model:
            return None

        try:
            full_prompt = f"{system_prompt}\n\n{prompt}"
            response = self.gemini_model.generate_content(
                full_prompt,
                generation_config={
                    "max_output_tokens": self.config.get("max_tokens", 500),
                    "temperature": self.config.get("temperature", 0.7)
                }
            )
            return response.text.strip()
        except Exception as e:
            print(f"[LLM] Gemini error: {e}")
            return None

    def _call_llm(self, prompt: str, system_prompt: str) -> Optional[str]:
        """Call available LLM provider."""
        # Try OpenAI first
        result = self._call_openai(prompt, system_prompt)
        if result:
            return result

        # Try Gemini
        result = self._call_gemini(prompt, system_prompt)
        if result:
            return result

        # Fallback to template
        print("[LLM] Using template-based generation")
        return None

    def generate_linkedin_post(self, lead_content: str, tone: str = "professional",
                               include_hashtags: bool = True) -> str:
        """
        Generate a LinkedIn post from a business lead.

        Args:
            lead_content: The lead content to base the post on
            tone: Post tone (professional, friendly, excited)
            include_hashtags: Whether to include hashtags

        Returns:
            Generated LinkedIn post text
        """
        system_prompt = f"""You are an expert LinkedIn content creator for a business professional.

Company Rules:
{self.company_rules}

Guidelines:
- Write engaging, professional LinkedIn posts
- Keep posts concise (150-300 words)
- Use a {tone} tone
- Focus on value proposition
- Include a call-to-action when appropriate
- Never share confidential information
- Always be polite and professional"""

        prompt = f"""Generate a LinkedIn post based on this business lead:

Lead Content:
{lead_content}

Requirements:
- Tone: {tone}
- Length: 150-300 words
- Focus on the business opportunity/value
- End with relevant hashtags"""

        result = self._call_llm(prompt, system_prompt)

        if result:
            return result

        # Template fallback
        return self._template_linkedin_post(lead_content, tone, include_hashtags)

    def generate_email_response(self, original_email: str, response_type: str = "sales_reply",
                                tone: str = "professional", sender_name: str = None) -> str:
        """
        Generate an email response.

        Args:
            original_email: The original email to respond to
            response_type: Type of response (sales_reply, general_reply, follow_up, decline, meeting_request)
            tone: Response tone
            sender_name: Name of the original sender

        Returns:
            Generated email response
        """
        system_prompt = f"""You are an expert email communicator.

Company Rules:
{self.company_rules}

Guidelines:
- Write clear, professional emails
- Match the requested tone
- Keep emails concise
- Always be polite and respectful
- Include appropriate greeting and sign-off
- Never make promises that can't be kept"""

        prompt = f"""Generate a {response_type.replace('_', ' ')} email response.

Original Email:
{original_email}

Requirements:
- Tone: {tone}
- Response Type: {response_type}
- Sender Name: {sender_name or 'Unknown'}
- Keep it concise and professional"""

        result = self._call_llm(prompt, system_prompt)

        if result:
            return result

        # Template fallback
        return self._template_email_response(original_email, response_type, tone, sender_name)

    def generate_tweet(self, topic: str, tone: str = "professional",
                       include_hashtags: bool = True) -> str:
        """
        Generate a tweet/X post.

        Args:
            topic: Topic to tweet about
            tone: Tweet tone
            include_hashtags: Whether to include hashtags

        Returns:
            Generated tweet (under 280 characters)
        """
        system_prompt = f"""You are an expert social media manager for Twitter/X.

Company Rules:
{self.company_rules}

Guidelines:
- Write engaging tweets under 280 characters
- Use a {tone} tone
- Include relevant hashtags when appropriate
- Never share confidential information
- Always be professional"""

        prompt = f"""Generate a tweet about this topic:

Topic: {topic}

Requirements:
- Tone: {tone}
- Maximum 280 characters
- Include 2-3 relevant hashtags"""

        result = self._call_llm(prompt, system_prompt)

        if result:
            # Ensure under 280 chars
            if len(result) > 280:
                result = result[:277] + "..."
            return result

        # Template fallback
        return self._template_tweet(topic, tone, include_hashtags)

    def generate_whatsapp_response(self, message: str, response_type: str = "positive",
                                   tone: str = "friendly") -> str:
        """
        Generate a WhatsApp response.

        Args:
            message: The received message
            response_type: Response type (positive, negative, neutral, meeting_request)
            tone: Response tone

        Returns:
            Generated WhatsApp response
        """
        system_prompt = f"""You are generating WhatsApp responses for a business professional.

Company Rules:
{self.company_rules}

Guidelines:
- Write natural, conversational WhatsApp messages
- Keep responses brief and friendly
- Match the requested tone
- Always be polite"""

        prompt = f"""Generate a WhatsApp response.

Received Message:
{message}

Requirements:
- Response Type: {response_type}
- Tone: {tone}
- Keep it brief and natural"""

        result = self._call_llm(prompt, system_prompt)

        if result:
            return result

        # Template fallback
        return self._template_whatsapp_response(message, response_type, tone)

    # ============================================================
    # Template-based fallback generators
    # ============================================================

    def _template_linkedin_post(self, lead_content: str, tone: str, include_hashtags: bool) -> str:
        """Template-based LinkedIn post generation."""
        # Extract key topic from lead
        words = lead_content.split()[:10]
        topic = ' '.join(words)

        tone_openers = {
            "professional": "Excited to share an update on our business initiatives.",
            "friendly": "Hey network! Wanted to share something exciting happening.",
            "formal": "I am pleased to announce a new business development.",
            "casual": "Quick update on something cool we're working on!",
            "excited": "Thrilled to share some amazing news with you all!"
        }

        opener = tone_openers.get(tone, tone_openers["professional"])

        post = f"""{opener}

We're currently exploring opportunities around {topic}...

Always grateful for the connections and opportunities in this amazing community. If you're working on similar initiatives, I'd love to connect and exchange ideas.

Feel free to reach out if you'd like to discuss further!"""

        if include_hashtags:
            post += "\n\n#Business #Networking #Growth #Opportunity"

        return post

    def _template_email_response(self, original_email: str, response_type: str,
                                  tone: str, sender_name: str) -> str:
        """Template-based email response."""
        name = sender_name or "there"

        templates = {
            "sales_reply": f"""Hi {name},

Thank you for reaching out. I appreciate your interest in our services.

I'd be happy to discuss how we can help with your needs. Would you be available for a quick call this week?

Looking forward to connecting.

Best regards,
[Your Name]""",
            "general_reply": f"""Hi {name},

Thank you for your email. I've received your message and will get back to you shortly.

Best regards,
[Your Name]""",
            "follow_up": f"""Hi {name},

Following up on our previous conversation. I wanted to check if you had any updates or questions.

Please don't hesitate to reach out if you need anything.

Best regards,
[Your Name]""",
            "decline": f"""Hi {name},

Thank you for reaching out. Unfortunately, we're unable to proceed at this time.

I appreciate your understanding and wish you the best with your project.

Best regards,
[Your Name]""",
            "meeting_request": f"""Hi {name},

I'd be happy to schedule a meeting to discuss this further.

Could you please share your availability for next week? I'll do my best to accommodate your schedule.

Looking forward to our conversation.

Best regards,
[Your Name]"""
        }

        return templates.get(response_type, templates["general_reply"])

    def _template_tweet(self, topic: str, tone: str, include_hashtags: bool) -> str:
        """Template-based tweet generation."""
        tweet = f"Excited about developments in {topic[:50]}! Great things happening. Stay tuned for more updates."

        if include_hashtags:
            tweet += " #Business #Growth"

        # Ensure under 280
        if len(tweet) > 280:
            tweet = tweet[:277] + "..."

        return tweet

    def _template_whatsapp_response(self, message: str, response_type: str, tone: str) -> str:
        """Template-based WhatsApp response."""
        templates = {
            "positive": "Hey! Thanks for reaching out. Yes, I'm available. Let's discuss the details!",
            "negative": "Hi! Thanks for the message. Unfortunately, I'm not available right now. Can we catch up later?",
            "neutral": "Hey! Got your message. Let me check and get back to you soon.",
            "meeting_request": "Hi! Sure, I'd be happy to meet. What day/time works best for you?"
        }
        return templates.get(response_type, templates["neutral"])

    def get_status(self) -> Dict[str, Any]:
        """Get generator status."""
        return {
            "provider": "openai" if self.openai_client else ("gemini" if self.gemini_model else "template"),
            "openai_available": OPENAI_AVAILABLE and self.openai_client is not None,
            "gemini_available": GEMINI_AVAILABLE and self.gemini_model is not None,
            "model": self.config.get("openai_model" if self.openai_client else "gemini_model"),
            "max_tokens": self.config.get("max_tokens"),
            "temperature": self.config.get("temperature"),
            "default_tone": self.config.get("default_tone")
        }


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for LLM Generator."""
    import argparse

    parser = argparse.ArgumentParser(description="LLM Content Generator - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Generate command
    gen_parser = subparsers.add_parser("generate", help="Generate content")
    gen_parser.add_argument("type", choices=["linkedin", "email", "tweet", "whatsapp"],
                            help="Content type")
    gen_parser.add_argument("--lead", help="Lead content (for LinkedIn)")
    gen_parser.add_argument("--original", help="Original email/message")
    gen_parser.add_argument("--topic", help="Topic (for tweet)")
    gen_parser.add_argument("--message", help="Message (for WhatsApp)")
    gen_parser.add_argument("--tone", default="professional",
                            choices=["professional", "friendly", "formal", "casual", "excited"])
    gen_parser.add_argument("--type-response", dest="response_type", default="sales_reply",
                            help="Response type for email")

    # Status command
    subparsers.add_parser("status", help="Show generator status")

    args = parser.parse_args()

    gen = LLMGenerator()

    if args.command == "generate":
        if args.type == "linkedin":
            if not args.lead:
                print("Error: --lead is required for LinkedIn posts")
                return
            result = gen.generate_linkedin_post(args.lead, args.tone)

        elif args.type == "email":
            if not args.original:
                print("Error: --original is required for email responses")
                return
            result = gen.generate_email_response(args.original, args.response_type, args.tone)

        elif args.type == "tweet":
            if not args.topic:
                print("Error: --topic is required for tweets")
                return
            result = gen.generate_tweet(args.topic, args.tone)

        elif args.type == "whatsapp":
            if not args.message:
                print("Error: --message is required for WhatsApp responses")
                return
            result = gen.generate_whatsapp_response(args.message, "positive", args.tone)

        print("\n" + "=" * 60)
        print(f"  Generated {args.type.upper()} Content")
        print("=" * 60)
        print(f"\n{result}\n")
        print("=" * 60)

    elif args.command == "status":
        status = gen.get_status()
        print("\n=== LLM Generator Status ===")
        for k, v in status.items():
            print(f"  {k}: {v}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
