<p align="center">
  <img src="assets/logo.svg" alt="OriginWeave symbol" width="64" height="64" />
</p>

<h1 align="center">OriginWeave</h1>

<p align="center"><strong>The infrastructure layer for a more traceable economy.</strong></p>

<p align="center">
  An AI-native Digital Product Passport reference implementation.<br />
  Connect a product to its materials, supply chain, and verifiable evidence.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-171717?style=flat-square" alt="MIT License" /></a>
  <a href="#why-originweave"><img src="https://img.shields.io/badge/GS1-Digital%20Link-171717?style=flat-square" alt="GS1 Digital Link" /></a>
  <a href="#why-originweave"><img src="https://img.shields.io/badge/GS1-EPCIS%20target-171717?style=flat-square" alt="GS1 EPCIS integration direction" /></a>
  <a href="#why-originweave"><img src="https://img.shields.io/badge/W3C-VC%20%2B%20DIDs-171717?style=flat-square" alt="W3C Verifiable Credentials and DIDs" /></a>
  <a href="#scope-and-attribution"><img src="https://img.shields.io/badge/Scope-Reference%20implementation-3f520e?style=flat-square" alt="Reference implementation" /></a>
</p>

<p align="center">
  <a href="#product-tour"><strong>Explore the product</strong></a>
  · <a href="#architecture">Architecture</a>
  · <a href="#quick-start">Run locally</a>
</p>

## Product statement

A product passport gives materials, supplier attestations, lifecycle records, and sustainability disclosures a shared product identity. OriginWeave brings that information together in a published record people can open from a QR code and systems can read as JSON-LD.

Consumers can check materials, origin, and care. Businesses can manage passport versions and attach evidence. Regulators can inspect credentials and version proofs, while recyclers can find material composition and recovery guidance.

## Product tour

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <a href="assets/readme/home.webp"><img src="assets/readme/home.webp" alt="OriginWeave homepage with its lime passport discovery interface" width="420" /></a><br />
      <strong>Product discovery</strong><br />
      From the homepage, go straight to the published passports.
    </td>
    <td width="50%" valign="top">
      <a href="assets/readme/directory.webp"><img src="assets/readme/directory.webp" alt="Product directory showing three sample garments and their product identities" width="420" /></a><br />
      <strong>Product directory</strong><br />
      Find sample garments by product name, GTIN, or batch.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <a href="assets/readme/passport.webp"><img src="assets/readme/passport.webp" alt="Desktop passport with role tabs, product identity, and material composition" width="420" /></a><br />
      <strong>Passport details</strong><br />
      Read the product identity, material breakdown, and evidence in one record.
    </td>
    <td align="center" valign="top">
      <a href="assets/readme/mobile.webp"><img src="assets/readme/mobile.webp" alt="Mobile product passport with product details and section navigation" width="150" /></a><br />
      <strong>Mobile experience</strong><br />
      Scan a product QR code to open its passport on a phone.
    </td>
  </tr>
</table>

## Why OriginWeave

- **GS1 Digital Link identity.** Resolve a GTIN with a batch or serial number to its published passport.
- **GS1 EPCIS integration.** Record supply-chain steps and lifecycle data in the passport schema. EPCIS is the integration target for exchanging events with external systems.
- **W3C Verifiable Credentials and DIDs.** Attach signed supplier attestations and verify their signatures against the issuer's `did:key`.
- **AI-native access.** Ground product Q&A and translation in structured passport data. AI-assisted checks help teams review draft records.
- **Tamper evidence.** Anchor a hash of a passport version when enabled. PostgreSQL stores the passport and its revision history.

## Architecture

```mermaid
flowchart TD
    UI["Consumer / Recycler / Regulator UI"]
    API["FastAPI · JSON-LD · Credentials · AI"]
    DB["PostgreSQL · Passports and evidence"]
    CHAIN["Solidity contract · Version hashes"]
    UI --> API
    API --> DB
    API --> CHAIN
```

## What is inside

| Layer | Implementation |
| --- | --- |
| Frontend | Next.js and React product directory, passport views, and authoring workspace |
| API | FastAPI resolver, publishing and verification endpoints, and optional AI services |
| Data layer | PostgreSQL, Alembic migrations, and versioned passport records |
| Standards | GS1 Digital Link and JSON-LD, with GS1 EPCIS as an event exchange integration target |
| Trust layer | W3C Verifiable Credentials, `did:key` issuers, and signature verification |
| Anchoring | Solidity contract and background worker for anchoring passport version hashes |

## Quick start

Use Bash with Git, Docker Compose, GNU Make, and Python 3. For this local demo, use a funded development account from the Hardhat node.

```bash
git clone https://github.com/yikechai777/OriginWeave.git
cd OriginWeave
cp .env.example .env
docker compose up -d --build hardhat
docker compose logs hardhat
```

Use a private key from the local Hardhat account list to initialize the worker.

```bash
read -r -s -p "Local Hardhat development key: " anchor_key
printf '\n'
ANCHOR_PRIVATE_KEY="$anchor_key" python3 scripts/setup_runtime.py
unset anchor_key

make build
make up
make migrate
make seed
```

Open the [Viewer](http://localhost:3130) or the [API docs](http://localhost:8080/docs). The local Compose setup uses the mock AI provider. Provider configuration and account setup are covered in [AI and email](AI_AND_EMAIL.md) and [Operations](OPERATIONS.md).

## Repository map

| Directory | Contents |
| --- | --- |
| [`api/`](api/) | FastAPI application, migrations, and API tests |
| [`web/`](web/) | Next.js interface and passport views |
| [`contracts/`](contracts/) | Solidity anchor contract and Hardhat tooling |
| [`deployment/`](deployment/) | Deployment and reverse proxy configuration |
| [`schemas/`](schemas/) | Textile passport schema |
| [`scripts/`](scripts/) | Setup and operations tooling |
| [`seed/`](seed/) | Sample textile passports and seed loader |
| [`assets/readme/`](assets/readme/) | Product screenshots |

## Scope and attribution

OriginWeave is a self-hosted reference implementation for building and evaluating digital product passport workflows. This repository provides no hosted service or compliance certification.

### Attribution

OriginWeave builds on **OpenDPP** by Nader Bennour. The Python package `opendpp` and Solidity contract `OpenDPPAnchor` retain their original identifiers. The [MIT License](LICENSE) preserves the upstream copyright notice.
