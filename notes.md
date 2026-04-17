```sh
export MY_DOMAIN=localhost:8000
export MY_DOMAIN=https://lab12-agent-production-4620.up.railway.app

curl ${MY_DOMAIN}/health


API_KEY=$(grep AGENT_API_KEY .env | cut -d= -f2)
curl -H "X-API-Key: $API_KEY" \
     -X POST ${MY_DOMAIN}/ask \
     -H "Content-Type: application/json" \
     -d '{"question": "What is deployment?"}'
```