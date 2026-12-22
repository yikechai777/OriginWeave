/* eslint-disable no-console */
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

import hre from "hardhat";

async function main() {
  if (hre.network.name === "sepolia") {
    if (!(process.env.SEPOLIA_RPC_URL_FILE || process.env.SEPOLIA_RPC_URL)) {
      throw new Error("Configure a Sepolia RPC before deployment");
    }
    const network = await hre.ethers.provider.getNetwork();
    if (network.chainId !== 11155111n) throw new Error("Sepolia deployment requires chain ID 11155111");
    if ((await hre.ethers.getSigners()).length === 0) throw new Error("Configure a dedicated test wallet secret file");
  }
  const [signer] = await hre.ethers.getSigners();
  if (!signer) throw new Error("No deployment signer is configured");
  const factory = await hre.ethers.getContractFactory("OpenDPPAnchor", signer);
  const contract = await factory.deploy();
  await contract.waitForDeployment();

  const address = await contract.getAddress();
  const deployer = await signer.getAddress();
  const networkName = hre.network.name;
  const chainId = Number(
    (await hre.ethers.provider.getNetwork()).chainId,
  );

  console.log(`OpenDPPAnchor deployed: ${address}`);
  console.log(`Network: ${networkName} (chainId=${chainId})`);
  console.log(`Deployer: ${deployer}`);

  // Persist deployment artifact so the API can find the address.
  const deployments = {
    network: networkName,
    chainId,
    address,
    deployer,
    deployedAt: new Date().toISOString(),
  };
  const outDir = join(__dirname, "..", "deployments");
  mkdirSync(outDir, { recursive: true });
  const outPath = join(outDir, `${networkName}.json`);
  writeFileSync(outPath, JSON.stringify(deployments, null, 2) + "\n");
  console.log(`Wrote deployment artifact: ${outPath}`);
}

main().catch((err) => {
  console.error(`Contract deployment failed (${err instanceof Error ? err.name : "Error"}). Check network, test balance and secret files; provider details are suppressed.`);
  process.exit(1);
});
