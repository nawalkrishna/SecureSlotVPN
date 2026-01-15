import asyncio
import asyncpg
import socket

# Common Supabase Regions
REGIONS = [
    'ap-southeast-1', 'ap-southeast-2', 'ap-south-1', 'ap-northeast-1', 'ap-northeast-2',
    'us-east-1', 'us-east-2', 'us-west-1', 'us-west-2',
    'eu-central-1', 'eu-west-1', 'eu-west-2', 'eu-west-3',
    'sa-east-1', 'af-south-1', 'me-south-1'
]

async def check_region(region):
    host = f"aws-0-{region}.pooler.supabase.com"
    user = "postgres.spzsyvxmtsmtoxngmxzr"
    url = f"postgresql://{user}:Database%408138063728@{host}:6543/postgres"
    
    try:
        # Check if hostname resolves first
        socket.gethostbyname(host)
    except:
        return None

    print(f"Checking {region} ({host})...")
    try:
        conn = await asyncio.wait_for(asyncpg.connect(url, statement_cache_size=0), timeout=5)
        print(f"   FOUND! Connection successful in {region}")
        await conn.close()
        return region
    except Exception as e:
        msg = str(e)
        if "Tenant or user not found" not in msg:
            print(f"   {region}: {msg[:50]}")
        return None

async def main():
    tasks = [check_region(r) for r in REGIONS]
    results = await asyncio.gather(*tasks)
    found = [r for r in results if r]
    if not found:
        print("\nNo working region found for project 'spzsyvxmtsmtoxngmxzr'.")
        print("Please verify the Project Ref and Region in Supabase settings.")

if __name__ == '__main__':
    asyncio.run(main())
