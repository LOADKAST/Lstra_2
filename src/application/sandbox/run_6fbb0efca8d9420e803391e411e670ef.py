import urllib.request
import json

# Fetch the raw JSON data from GitHub API
url = "https://api.github.com/repos/torvalds/linux"
response = urllib.request.urlopen(url)
data = json.loads(response.read())

# Extract the counts
stargazers_count = data['stargazers_count']
forks_count = data['forks_count']

# Print them to console
print(f"Stars: {stargazers_count}")
print(f"Forks: {forks_count}")

# Calculate the ratio
if forks_count > 0:
    ratio = stargazers_count / forks_count
    print(f"Ratio (stars/forks): {ratio:.2f}")
else:
    print("Ratio: undefined (no forks)")