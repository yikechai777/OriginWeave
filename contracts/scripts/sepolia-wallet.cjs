/* Create or inspect a dedicated test wallet without printing its private key. */
const { createRequire } = require("node:module");
const { Wallet } = createRequire(require.resolve("@nomicfoundation/hardhat-toolbox"))("ethers");
const { existsSync, mkdirSync, readFileSync, writeFileSync } = require("node:fs");
const { dirname } = require("node:path");

try {
  if (process.argv.length !== 3) throw new Error("Supply one protected key-file path");
  const path = process.argv[2];
  let wallet;
  if (existsSync(path)) {
    wallet = new Wallet(readFileSync(path, "utf8").trim());
  } else {
    wallet = Wallet.createRandom();
    mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
    writeFileSync(path, wallet.privateKey + "\n", { flag: "wx", mode: 0o600 });
  }
  console.log(`Sepolia test wallet address: ${wallet.address}`);
  console.log("Private key remains in the selected file. Fund this address with faucet test ETH only.");
} catch {
  console.error("Test wallet setup failed. Check the explicit file path and existing key format; no secret was printed.");
  process.exitCode = 1;
}
