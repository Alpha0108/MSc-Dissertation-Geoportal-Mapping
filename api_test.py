import requests


def test_portal_api(portal_name, url):
    print(f"Testing connection to {portal_name}...")
    try:
        # We add rows=10 so we only ask for a tiny bit of data as a test
        response = requests.get(f"{url}?rows=10", timeout=10)

        # Check if the connection was successful (Status Code 200)
        if response.status_code == 200:
            print(f"✅ Success! Connected to {portal_name} API.")
            data = response.json()

            # Print out the first few dataset names sent back by the portal
            datasets = data.get('result', [])
            print(f"Sample datasets found: {datasets[:5]}\n")
        else:
            print(f"❌ Failed. Server responded with status code: {response.status_code}\n")

    except Exception as e:
        print(f"💥 Error connecting to {portal_name}: {e}\n")


# The official CKAN API endpoints for both countries
uk_endpoint = "https://data.gov.uk/api/3/action/package_list"
canada_endpoint = "https://open.canada.ca/data/api/3/action/package_list"

# Run the tests
test_portal_api("UK (data.gov.uk)", uk_endpoint)
test_portal_api("Canada (open.canada.ca)", canada_endpoint)