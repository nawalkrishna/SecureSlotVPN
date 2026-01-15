import asyncio
import asyncpg
import sys

async def test_connection(region):
    url = f"postgresql://postgres.spzsyvxmtsmtoxngmxzr:Database%408138063728@aws-0-{region}.pooler.supabase.com:6543/postgres"
    print(f"Testing {region}...")
    try:
        conn = await asyncio.wait_for(asyncpg.connect(url, statement_cache_size=0), timeout=10)
        print(f"   SUCCESS in {region}!")
        await conn.close()
        return True
    except Exception as e:
        print(f"   Failed in {region}: {str(e)[:100]}")
        return False

async def main():
    regions = ['ap-southeast-1', 'ap-south-1', 'ap-southeast-2', 'us-east-1', 'eu-central-1']
    for r in regions:
        if await test_connection(r):
            print(f"\nFound working region: {r}")
            break

if __name__ == '__main__':
    asyncio.run(main())
