# Ownership and supplier reviews

`e125_claims` preserves existing products and suppliers with **unverified** trust labels. Existing publicly released passports are retained, but registration alone never becomes reviewed ownership. Administrative ownership review is not an automatic GS1 registry lookup or certification of product facts.

## GTIN ownership

Verified product accounts submit `POST /api/claims` with exact `gtin`, `legal_name`, `contact`, `evidence`, optional `registration_id` and optional HTTPS `evidence_url`. GTIN length/format matches ProductCreate. Leading zeroes and exact identifiers are retained. The service stores links as evidence for manual review; it never fetches arbitrary evidence URLs.

Submission works even when another account registered a private product. The response does not return the original product ID, name, owner or private passport content. Duplicate pending submissions by one requester return 409.

`GET /api/claims?status=pending&limit=25&offset=0` returns `{items,total,limit,offset}`. Administrators see all claims; other product roles see their own. A claim contains `id,gtin,requestor_id,legal_name,contact,evidence,evidence_url,registration_id,status,reviewer_id,review_reason,created_at,reviewed_at`.

Only a verified administrator can `POST /api/claims/{id}/review` with `{decision:"approve"|"reject",reason}`. Self-review is forbidden and a reason is mandatory. Approvals use a per-GTIN PostgreSQL advisory lock and a product row lock. Exactly one active approval is permitted by a partial unique index. Competing pending claims become superseded; a later independently submitted claim can replace the prior effective approval after another review.

Claims can be approved before a product exists. Such approval reserves the GTIN without inventing a product record. `apply_registration_claim(session,user,product)` must run before adding a newly created Product: the approved claimant can create its real product, other members receive 403, and staff registration preserves the approved claimant as owner. Products without approval may still be created privately.

Approval of an existing product sets `owner_id`, `verified_owner_id` and `ownership_verified` atomically. When ownership changes, the lifecycle transfer helper withdraws previously public records and discards old drafts in the same transaction. Old private records retain their previous private owner; product transfer does not transfer private drafts or attachments. A fixed public withdrawal notice avoids publishing confidential review reasons. The original owner and acting reviewer remain in private audit history.

Members must pass `require_publish_ownership(session,user,product)` before public publication. Staff can retain or operate unverified demonstration records, but cannot make an unreviewed product display a verified ownership label. ProductRead exposes only the `ownership_verified` label; internal owner UUIDs are not added to the public product schema.

`GET /api/trust/products/{gtin}` returns `{gtin,ownership_verified,legal_name}`. Unreviewed or unknown GTINs have the same false/null response, preventing disclosure of private product contents.

## Supplier organizations

Supplier key provisioning and signing grants remain separate administrative operations. A verified issuer with an explicit SupplierGrant can submit evidence for its supplier. Administrators can also submit evidence, but another administrator must review their submission. Membership alone does not authorize representing any supplier.

`GET /api/supplier-reviews/eligible` returns a **bare list** of `{id,name,verification_status}`. Issuers see granted suppliers even before verification; administrators see all. This list does not call the signing verification gate, so unreviewed suppliers remain available for the review workflow.

`POST /api/supplier-reviews` accepts the evidence fields above plus `supplier_id` instead of `gtin`. One pending review per supplier is allowed. Submission sets the supplier status to pending and pauses new issuance until review. `GET /api/supplier-reviews` returns the same paginated envelope as claims; issuers see only their authorized suppliers' submissions.

`POST /api/supplier-reviews/{id}/review` accepts the same decision and reason. Only administrators can decide; self-review is forbidden. An approval changes `Supplier.verification_status` to approved but does not grant roles or SupplierGrant records. A rejection stores its reason and leaves issuance disabled. Existing supplier rows default to unverified.

`require_supplier_verified(session,supplier_id)` locks and checks the supplier before issuing a credential. Its row lock serializes issuance with organization review. Signature verification of existing credentials remains independent from this administrative organization review.

`GET /api/trust/suppliers/{supplier_id}` returns `{supplier_id,verification_status,legal_name}` without contact or supporting evidence. Legal name is returned only while the supplier is approved. All review and trust responses are no-store; mutating authenticated requests require the allowed Origin.
