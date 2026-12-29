"""Constants for the ChatGPT anonymous API client."""

ANON_BASE_URL = "https://chatgpt.com"
ANDROID_BASE_URL = "https://android.chat.openai.com"

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
]

DEFAULT_USER_AGENT = UA_POOL[0]

DEFAULT_HEADERS = {
    "User-Agent": DEFAULT_USER_AGENT,
    "Content-Type": "application/json",
    "Origin": "https://chatgpt.com",
    "Referer": "https://chatgpt.com/",
    "sec-ch-ua": '"Chromium";v="140", "Google Chrome";v="140", "Not?A_Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}

# Endpoint map (verified live)
ENDPOINT_SENTINEL = "/backend-anon/sentinel/chat-requirements"
ENDPOINT_CONDUIT = "/backend-anon/f/conversation/prepare"
ENDPOINT_CONVERSATION = "/backend-anon/f/conversation"
ENDPOINT_SESSION = "/api/auth/session"
ENDPOINT_CSRF = "/api/auth/csrf"
