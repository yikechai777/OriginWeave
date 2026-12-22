import "@nomicfoundation/hardhat-toolbox";
import type { HardhatUserConfig } from "hardhat/config";
import { readFileSync } from "node:fs";

const AMOY_RPC_URL = process.env.AMOY_RPC_URL ?? "https://rpc-amoy.polygon.technology";
function secretValue(file: string | undefined, fallback: string): string {
  if (!file) return fallback;
  try { return readFileSync(file, "utf8").trim(); }
  catch { throw new Error("Deployment secret file is unavailable"); }
}
const DEPLOYER_PRIVATE_KEY = secretValue(process.env.DEPLOYER_PRIVATE_KEY_FILE, process.env.DEPLOYER_PRIVATE_KEY ?? "");
const SEPOLIA_RPC_URL = secretValue(process.env.SEPOLIA_RPC_URL_FILE, process.env.SEPOLIA_RPC_URL ?? "");

const config: HardhatUserConfig = {
  solidity: {
    version: "0.8.24",
    settings: {
      optimizer: { enabled: true, runs: 200 },
    },
  },
  networks: {
    sepolia: {
      // An unset RPC never selects a public provider or another network implicitly.
      url: SEPOLIA_RPC_URL || "http://127.0.0.1:1",
      chainId: 11155111,
      accounts: DEPLOYER_PRIVATE_KEY ? [DEPLOYER_PRIVATE_KEY] : [],
    },
    // Local Hardhat node — used by the docker-compose `hardhat` service.
    localhost: {
      url: "http://localhost:8545",
      chainId: 31337,
    },
    // Polygon Amoy testnet — set DEPLOYER_PRIVATE_KEY to deploy here.
    amoy: {
      url: AMOY_RPC_URL,
      chainId: 80002,
      accounts: DEPLOYER_PRIVATE_KEY ? [DEPLOYER_PRIVATE_KEY] : [],
    },
  },
};

export default config;
