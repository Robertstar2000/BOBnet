
def post_to_social(content, platform="twitter"):
    print(f"Posting to {platform}: {content}")
    return {"status": "queued", "platform": platform}
