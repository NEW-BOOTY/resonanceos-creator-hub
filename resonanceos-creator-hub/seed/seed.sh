#!/bin/bash
API="http://localhost:8080/api"
echo "Seeding Data..."

# Register Users
curl -s -X POST "$API/auth/register" -H "Content-Type: application/json" -d '{"email":"creator@demo.com", "password":"password"}'
curl -s -X POST "$API/auth/register" -H "Content-Type: application/json" -d '{"email":"buyer@demo.com", "password":"password"}'

# Login Creator to get Token
TOKEN=$(curl -s -X POST "$API/auth/login" -H "Content-Type: application/json" -d '{"email":"creator@demo.com", "password":"password"}' | grep -o '"token":"[^"]*' | cut -d'"' -f4)

# Create Asset
echo "Fake Asset Content" > /tmp/asset.bin
curl -s -X POST "$API/assets/upload?title=Quantum%20Shader%20Pack&price_cents=5000" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@/tmp/asset.bin"

echo "Seeding Complete."
