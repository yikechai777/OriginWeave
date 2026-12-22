# Sepolia for the existing IP demo

The optional compose.sepolia-demo.yml overlay adds Ethereum Sepolia to the existing HTTP IP demo. It preserves the demo database, accounts, attachments, signer and Mailpit. AI remains mocked and mailbox delivery remains internal unless configured separately.

The network is pinned to chain ID 11155111 in the deployment tool, API and worker. Wrong-network RPC responses are rejected before signing and verification. This is test-network evidence.

## Prepare

Confirm the actual project/source path using sudo docker compose ls. Preserve the current database password. Do not rerun deploy_ip_demo.py or the seed loader to upgrade an existing site.

Create and verify an encrypted database/attachment/signing-key backup and retain rollback image tags before changing application images.

Build the deployment tool from the actual checkout root:

    docker build --target sepolia -f contracts/Dockerfile -t originweave-contracts:sepolia .

The image includes compiled artifacts and no secrets. In a protected server directory, save rpc_url (the actual Sepolia HTTPS endpoint) and anchor_key (0x followed by the private key's 64 hexadecimal characters), both mode 0600. Use a dedicated test wallet with Sepolia faucet ETH.

The wallet helper contracts/scripts/sepolia-wallet.cjs accepts one explicitly mounted key-file path. It creates a wallet or preserves an existing one, and prints only its public address. Write existing private keys directly into protected files through a secure editor.

Run the read-only check:

    python3 scripts/check_sepolia.py --rpc-file /actual/protected/rpc_url --wallet PUBLIC_ADDRESS

All paths and addresses above are operator inputs. The checker reports exact integer gas-price/balance values without signing or printing the RPC URL.

## Deploy and activate

Mount the protected directory read-only at /test-secrets and a writable artifact directory at /app/deployments. Set SEPOLIA_RPC_URL_FILE=/test-secrets/rpc_url and DEPLOYER_PRIVATE_KEY_FILE=/test-secrets/anchor_key when running the image. Its default command deploys to Sepolia. Preserve the resulting sepolia.json and verify its actual address:

    python3 scripts/check_sepolia.py --rpc-file /actual/protected/rpc_url --contract ACTUAL_CONTRACT

Bytecode presence alone does not establish ABI compatibility; use the project's completed deployment artifact and subsequent anchor verification.

Fill .env.sepolia from .env.sepolia.example with the actual secret directory, deployed address and explicit positive limits. Limits are operating policies in wei, not observed network prices.

Validate the overlay with the actual existing project name:

    docker compose --project-name ACTUAL_PROJECT --env-file .env.ip-demo --env-file .env.sepolia -f compose.ip-demo.yml -f compose.sepolia-demo.yml config --quiet

After the backup and image rebuild, run the migration job under the combined configuration, recreate API/web and start anchor-worker. Preserve existing records and volumes. The API receives the RPC secret; only the worker mounts the chain signing key.

After activation, use that wallet exclusively through this worker on this chain so other senders do not interfere with its nonce.

## Verify

The public /api/anchor/config must show chain=sepolia, expected_chain_id=11155111 and the actual contract address. Operations labels the test network. Queue one published sample, wait for confirmed, then verify its snapshot through the public verification endpoint and Sepolia explorer link.

The spending guard remains enabled on Sepolia. Zero limits block new signatures; saved transactions retain their recovery path. Historical proofs retain their original network labels.
