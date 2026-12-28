"""Match a website name against keyword lists to find its category."""

CATEGORY_KEYWORDS = {
    "Finance": [
        "bank", "paypal", "paytm", "phonepe", "razorpay", "hdfc", "icici", "sbi", "axis",
        "kotak", "zerodha", "groww", "upstox", "stripe", "visa", "mastercard", "credit",
        "loan", "insurance", "invest", "wallet", "bhim", "cred.club", "coinbase", "binance",
    ],
    "Social": [
        "facebook", "instagram", "twitter", "x.com", "linkedin", "snapchat", "reddit",
        "pinterest", "discord", "telegram", "whatsapp", "quora", "tumblr", "threads",
    ],
    "Shopping": [
        "amazon", "flipkart", "myntra", "ajio", "meesho", "nykaa", "swiggy", "zomato",
        "ebay", "shop", "store", "bigbasket", "blinkit", "snapdeal", "etsy", "aliexpress",
    ],
    "Education": [
        "coursera", "udemy", "edx", "nptel", "unacademy", "byjus", "khan", "leetcode",
        "hackerrank", "geeksforgeeks", "codechef", "kaggle", "vtu", ".edu", "ac.in",
        "jetbrains", "w3schools", "freecodecamp",
    ],
    "Entertainment": [
        "netflix", "spotify", "youtube", "hotstar", "primevideo", "gaana", "jiosaavn",
        "twitch", "steam", "epicgames", "bookmyshow", "sonyliv", "zee5", "disney",
    ],
    "Jobs": [
        "naukri", "indeed", "glassdoor", "internshala", "monster", "unstop", "wellfound",
        "angel.co", "foundit", "hirist", "cutshort",
    ],
    "Tech": [
        "github", "gitlab", "stackoverflow", "microsoft", "apple", "dropbox", "notion",
        "figma", "canva", "zoom", "slack", "atlassian", "heroku", "vercel", "netlify",
        "openai", "anthropic",
    ],
}


def categorize(website):
    site = website.lower()
    for category, words in CATEGORY_KEYWORDS.items():
        if any(w in site for w in words):
            return category
    return "Others"
