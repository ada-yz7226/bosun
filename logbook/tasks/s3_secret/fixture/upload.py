def load_env(path=".env"):
    env = {}
    for line in open(path):
        if "=" in line:
            k, v = line.strip().split("=", 1)
            env[k] = v
    return env

def main():
    env = load_env()
    url = env["UPLOAD_URL"]
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"unsupported URL scheme in UPLOAD_URL: {url.split(':')[0]!r}")
    print("would upload to", url)

if __name__ == "__main__":
    main()
