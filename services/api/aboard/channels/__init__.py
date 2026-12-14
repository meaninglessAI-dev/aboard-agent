"""Channel adapters: talk to the same agent from anywhere.

Order: web UI first, then Telegram, Discord, and WhatsApp (official
Cloud API). Identity linking ensures only the owner can command the agent.
"""

CHANNELS = ["web", "telegram", "discord", "whatsapp"]
