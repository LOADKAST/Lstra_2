import urllib.request
import time
import socket

def check_google_latency():
    url = "https://www.google.com"
    start_time = time.time()
    
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            end_time = time.time()
            latency_ms = (end_time - start_time) * 1000
            status_code = response.status
            
            print("=" * 50)
            print("Google Connection Report")
            print("=" * 50)
            print(f"URL: {url}")
            print(f"Status Code: {status_code}")
            print(f"Latency: {latency_ms:.2f} ms")
            print(f"Connection Status: SUCCESS")
            print("=" * 50)
            
    except urllib.error.URLError as e:
        print("=" * 50)
        print("Google Connection Report")
        print("=" * 50)
        print(f"URL: {url}")
        print(f"Status Code: FAILED")
        print(f"Latency: N/A")
        print(f"Connection Status: FAILED")
        print(f"Error: {e.reason}")
        print("=" * 50)
    except Exception as e:
        print("=" * 50)
        print("Google Connection Report")
        print("=" * 50)
        print(f"URL: {url}")
        print(f"Status Code: FAILED")
        print(f"Latency: N/A")
        print(f"Connection Status: FAILED")
        print(f"Error: {str(e)}")
        print("=" * 50)

if __name__ == "__main__":
    check_google_latency()