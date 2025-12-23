"""
Quick setup script for Python voice agent server
"""
import sys
import subprocess
import os

def run_command(cmd, description):
    """Run a command and print status"""
    print(f"\n{'='*60}")
    print(f"📌 {description}")
    print(f"{'='*60}")
    try:
        result = subprocess.run(cmd, shell=True, check=True, capture_output=True, text=True)
        print(result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error: {e}")
        print(e.stderr)
        return False

def check_python_version():
    """Check if Python version is 3.8+"""
    version = sys.version_info
    print(f"🐍 Python version: {version.major}.{version.minor}.{version.micro}")
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        print("❌ Python 3.8 or higher is required")
        return False
    print("✅ Python version is compatible")
    return True

def check_env_file():
    """Check if .env file exists"""
    if os.path.exists('.env'):
        print("✅ .env file found")
        return True
    else:
        print("⚠️  .env file not found")
        print("📝 Please copy .env.example to .env and configure:")
        print("   cp .env.example .env")
        return False

def install_dependencies():
    """Install Python dependencies"""
    return run_command(
        "pip install -r requirements.txt",
        "Installing dependencies from requirements.txt"
    )

def check_audioop():
    """Check if audioop is available (built-in in Python 3.x)"""
    try:
        import audioop
        print("✅ audioop module available (built-in)")
        return True
    except ImportError:
        print("❌ audioop not available")
        return False

def main():
    print("""
╔═══════════════════════════════════════════════════════════╗
║   Ram Dalal Holidays Voice Agent - Python Setup          ║
║   Technology: ARIA Audio + Your Business Logic            ║
╚═══════════════════════════════════════════════════════════╝
    """)
    
    steps = [
        ("Checking Python version", check_python_version),
        ("Checking audioop availability", check_audioop),
        ("Installing dependencies", install_dependencies),
        ("Checking .env configuration", check_env_file),
    ]
    
    all_success = True
    for description, func in steps:
        print(f"\n🔄 {description}...")
        if not func():
            all_success = False
            if description != "Checking .env configuration":  # .env is optional for first run
                print(f"❌ Failed: {description}")
                break
    
    print("\n" + "="*60)
    if all_success:
        print("✅ Setup completed successfully!")
        print("\n📋 Next steps:")
        print("1. Configure .env file with your credentials")
        print("2. Run: python server.py")
        print("3. Expose with ngrok: ngrok http 5050")
        print("4. Configure Twilio webhook to your ngrok URL/twilio/voice")
    else:
        print("❌ Setup incomplete. Please fix the errors above.")
    print("="*60)

if __name__ == "__main__":
    main()
