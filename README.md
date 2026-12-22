<p align="center">
  <img src="assets/logo.svg" alt="OriginWeave" width="104" height="104" />
</p>

<h1 align="center">OriginWeave</h1>

<p align="center"><strong>The Digital Product Passport infrastructure for a more traceable economy.</strong></p>

<p align="center">
  An AI-native, standards-aware reference implementation for creating, verifying, and exploring product data across its lifecycle.
</p>

<p align="center">
  <a href="https://github.com/yikechai777/OriginWeave/blob/main/LICENSE">MIT License</a> ·
  <a href="https://github.com/yikechai777/OriginWeave/tree/main/docs">Documentation</a> ·
  <a href="https://github.com/yikechai777/OriginWeave/issues">Issues</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-reference%20implementation-111827" alt="Reference implementation" />
  <img src="https://img.shields.io/badge/standards-GS1%20%7C%20EPCIS%20%7C%20W3C-059669" alt="Standards" />
  <img src="https://img.shields.io/badge/license-MIT-2563eb" alt="MIT License" />
</p>

---

## A product passport that people can actually use

OriginWeave turns complex product records into a clear, verifiable journey. It brings together product identity, supplier attestations, lifecycle events, sustainability data, and AI-assisted exploration in one full-stack workspace.

The experience is designed for three audiences at once. Consumers get a readable product story. Businesses get structured, interoperable data. Regulators and recyclers get the evidence behind each claim.

## Product tour

<table>
  <tr>
    <td width="50%"><img src="assets/readme/home.webp" alt="OriginWeave home page" /></td>
    <td width="50%"><img src="assets/readme/directory.webp" alt="Product directory" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Explore the product passport experience</sub></td>
    <td align="center"><sub>Browse products and their records</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/readme/passport.webp" alt="Digital product passport" /></td>
    <td width="50%"><img src="assets/readme/mobile.webp" alt="Mobile product view" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Inspect identity, materials, and certifications</sub></td>
    <td align="center"><sub>Designed for a focused mobile flow</sub></td>
  </tr>
</table>

## Why OriginWeave

Most DPP prototypes stop at a QR code or a blockchain transaction. OriginWeave treats the passport as a living information layer.

- **Identity** follows GS1 Digital Link patterns.
- **Lifecycle data** is modeled around GS1 EPCIS 2.0 concepts.
- **Trust** is expressed with W3C Verifiable Credentials and DIDs.
- **On-chain anchoring** provides tamper evidence without turning the chain into the primary database.
- **AI-native access** makes structured DPP data useful to both people and agents.

## Architecture

```text
Consumer / Recycler / Regulator UI
                │
                ▼
       DPP Resolver & API Layer
       FastAPI · JSON-LD · VC · AI
          │                 │
          ▼                 ▼
     PostgreSQL       Solidity anchor
       JSONB data       Polygon testnet
```

| Layer | Technology |
| --- | --- |
| Frontend | Next.js and Tailwind CSS |
| API | FastAPI and Python |
| Data | PostgreSQL with JSONB |
| Semantics | GS1 Digital Link, EPCIS, JSON-LD |
| Trust | W3C Verifiable Credentials and DIDs |
| Anchoring | Solidity on Polygon Amoy |

## Quick start

You need Docker and Make.

```bash
git clone https://github.com/yikechai777/OriginWeave.git
cd OriginWeave
make build
make up
make migrate
make seed
```

Then open the viewer at [http://localhost:3030](http://localhost:3030). API documentation is available at [http://localhost:8080/docs](http://localhost:8080/docs).

## Repository map

- `web/` — Next.js viewer and product experiences
- `api/` — FastAPI resolver and service layer
- `contracts/` — Solidity anchoring contracts
- `schemas/` — DPP and product schemas
- `seed/` — Sample textile product data
- `assets/readme/` — Screenshots used in this README

## Scope

OriginWeave is an open-source reference implementation and a forkable engineering foundation. It is not a hosted service, a compliance certification, or legal advice. The current release focuses on textile products, with battery and electronics modules planned for future work.

## Attribution

OriginWeave retains the original OpenDPP identifiers and attribution where they remain part of the source. The project is distributed under the [MIT License](LICENSE).

<a href="https://github.com/yikechai777/OriginWeave/issues">Questions or ideas? Open an issue →</a>
