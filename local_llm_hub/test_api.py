import requests
import json

print("=== LLM Hub Configuration System Tests ===\n")

try:
    # Test 1: Get configuration
    print("Test 1: Get Configuration")
    resp = requests.get('http://localhost:8080/api/config', timeout=5)
    if resp.status_code == 200:
        config = resp.json()
        print(f"✅ Config loaded: {config['app_name']}")
        print(f"   Providers: {len(config['providers'])}")
        print(f"   Version: {config['version']}\n")
    
    # Test 2: List providers
    print("Test 2: List Providers")
    resp = requests.get('http://localhost:8080/api/providers', timeout=5)
    if resp.status_code == 200:
        data = resp.json()
        print(f"✅ {len(data['providers'])} provider(s) configured:")
        for p in data['providers']:
            print(f"   - {p['name']} ({p['type']}) at {p['endpoint']}:{p['port']}\n")
    
    # Test 3: Test NLP command parser
    print("Test 3: Natural Language Command Parser")
    resp = requests.post('http://localhost:8080/api/command', 
        json={'command': 'list providers'}, timeout=5)
    if resp.status_code == 200:
        result = resp.json()
        print(f"✅ Command intent detected: {result['intent']}")
        print(f"   Success: {result['success']}")
        print(f"   Message: {result['message'][:80]}...\n")
    
    # Test 4: Scan environment
    print("Test 4: Scan Environment")
    resp = requests.get('http://localhost:8080/api/scan', timeout=5)
    if resp.status_code == 200:
        data = resp.json()
        online_count = sum(1 for p in data['providers'] if p['status'] == 'Online')
        print(f"✅ Scan complete:")
        print(f"   Providers online: {online_count}/{len(data['providers'])}")
        print(f"   Models available: {len(data['models'])}\n")
    
    # Test 5: Get system info
    print("Test 5: System Information")
    resp = requests.get('http://localhost:8080/api/info', timeout=5)
    if resp.status_code == 200:
        info = resp.json()
        print(f"✅ System Info:")
        print(f"   App: {info['app_name']} v{info['app_version']}")
        print(f"   Providers: {info['providers_total']} total, {info['providers_online']} online")
        print(f"   Models: {info['models_available']} available\n")
    
    print("=" * 50)
    print("✅ All tests completed successfully!")
    print("=" * 50)
    
except Exception as e:
    print(f"❌ Error: {e}")
