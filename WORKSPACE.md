# OriginWeave 工作台与发布流程

## 本地使用

- 登录、注册和邮箱验证：http://localhost:3130/workspace
- 开发邮件收件箱：http://localhost:8025 。本地邮件由 Mailpit 接收，不会发到外部邮箱。
- 首次使用现有账号时，登录后输入邮箱和当前密码，完成验证码验证；原有角色及产品归属保留。
- 新注册账号验证后获得普通产品账号。供应商签发及存证权限仍由管理员授予。
- 邮件发送有 60 秒间隔，验证码有效期 10 分钟。忘记密码完成后旧登录会话失效，需要用新密码登录。

开发环境首次启动先运行 `python scripts/setup_runtime.py` 准备运行密钥，然后构建并启动服务、执行 `alembic upgrade head`；完整启动及账号说明见 OPERATIONS.md、EMAIL_ACCOUNTS.md。不要将开发 Compose 作为公网部署配置。

## 产品与护照

1. 在 Create a passport 输入产品名称和 GTIN，可先保存未完成的私有草稿。
2. 在 My workspace 的 My passports 找到草稿，补充品牌、材质、产地及护理信息。
3. 点击 Check passport，修正校验问题后点击 Publish passport。只有发布的数据进入公共目录和二维码解析。
4. 从 My products 或护照条目点击 Add batch，为同一产品建立新的批次草稿。
5. 发布后的数据不能直接修改。使用最新版的 Create revision 复制为下一版草稿，编辑后再次发布。
6. 二维码保持产品／批次／序列号链接，打开最新已发布版本。View this version 查看具体历史数据，既有签发和存证继续关联原记录。

草稿首次保存后产品 ID、批次和序列号固定；版本内展示名称可修订。公共 `GET /api/dpp/{record_id}` 可以读取具体已发布历史版本，草稿读取需要归属权限。普通账号只管理自己的产品；运营和管理员按现有授权管理。

为兼容已有 API 客户端，`POST /api/dpp` 默认状态仍为 published，并执行完整校验。新前端明确提交 draft，再调用独立发布接口。API 使用方保存未完成数据时也必须明确传入 `status: "draft"`。

## 本次验收（2026-11-18）

- 后端 79 项测试及 Ruff 通过；迁移执行到 e122_lifecycle。
- 生产 API 和 Web 镜像构建通过，Web 构建包含 TypeScript 检查。
- 浏览器实测邮箱激活、私有未完成草稿、重新编辑发布、已有产品新批次、修订及旧版保留、二维码下载、密码重置与新密码邮箱登录。
- 实测重置后旧会话及旧密码失效；发布成功但响应丢失后重试可恢复已发布结果。
- 工作台已检查 320px、390px 布局；账号流程刷新恢复及旧账号绑定重发另有浏览器契约检查。
- 独立 PostgreSQL 环境验证并发修订；独立部署环境验证加密备份、恢复、数据摘要和签名密钥恢复，未用测试数据替换主数据库。

公网域名、服务器、SMTP 服务和告警接收目标尚未确定。生产 Compose、自动 HTTPS 配置、监控规则和加密备份工具已经准备；真实证书签发、SMTP 投递及外部通知须在配置确定后继续验收，当前没有进行公网部署。

## 持续管理更新（2026-11-19）

- 新增 `/account` 安全中心，可修改密码、查看有效登录会话、撤销单个其他会话或一次撤销所有其他会话。改密会轮换当前 Cookie、使所有旧会话及邮件验证码失效。
- 工作台支持废弃草稿，废弃后保留数据和操作审计，可筛选查看。已发布、已废弃的记录不能直接修改。首次草稿废弃后可以为同一身份重建；修订草稿废弃后可从最新发布版本重新修订，版本号继续递增。
- 编辑时有未保存提示及离开确认。服务器通过编辑修订号拦截过期保存、发布和废弃请求，返回 409；前端保留本地表单，只有明确确认后才重新载入服务器数据。
- View this version 现在包含分页历史、结构化数据、两个版本的字段差异及完整版本 JSON 导出。比较保留精确键名，数组按位置比较；导出由浏览器本地生成，不上传到第三方。
- 产品或草稿创建成功但响应丢失时，前端通过本人目录和完全一致的数据恢复记录，避免重复创建。发布结果恢复也会核对本次提交的数据，不将其他会话发布的内容当作本地修改已保存。

接口变化：`PUT /api/dpp/{id}` 的原请求体现在必须增加 `expected_revision`。发布与废弃分别为 `POST /api/dpp/{id}/publish`、`POST /api/dpp/{id}/discard`，请求体均为 `{ "expected_revision": 当前记录的edit_revision }`。先读取记录获得编辑修订号；冲突后重新读取并由用户决定如何处理，不能盲目重试覆盖。

本次迁移为 `e123_account_security`、`e124_draft_controls`。升级应用前先备份并执行 `alembic upgrade head`。e124 禁止单独降级：旧应用可能错误公开废弃草稿，回退必须恢复相互匹配的数据库备份和应用镜像。生产部署仍按照 OPERATIONS.md 的迁移门禁与备份步骤执行。

本轮验收：93 项后端测试、Ruff、7 项差异比较测试及生产 Web 镜像构建通过。真实 PostgreSQL 并发保存、发布与废弃竞争验证通过；浏览器验证了改密和会话撤销、草稿冲突与重新载入、离开确认、废弃重建、结构化历史与导出、创建／发布响应丢失后的恢复；账号和版本对比页面已检查 320px、390px 布局。测试账号与数据仅存在于隔离临时库，验收后清理。


## Ownership, withdrawals and version files

Members can save private drafts immediately. Before publishing, submit the GTIN evidence from `/reviews` and obtain approval from another administrator. A reviewed ownership transfer withdraws the previous owner's public passports and isolates their private drafts and files. Supplier representatives use the supplier organization tab; approval does not replace a supplier signing grant.

Use Edit draft to upload images or supporting documents. Uploads are private by default; explicitly public files become available with publication. File changes increment the saved draft revision. See [ATTACHMENTS.md](ATTACHMENTS.md).

The workspace Withdraw action requires a public reason and the current revision. The public resolver displays a withdrawal notice and keeps the immutable historical records. In Operations, use Historical credentials and a record ID from version history to revoke credentials even after withdrawal. Signature validity, current platform status, certificate dates, issuer review and passport availability are verified separately. A valid signature alone does not make a revoked credential valid.

Operations now offers Recycled content and Certification forms. Choose an approved supplier and a material from the selected passport, or enter certificate details and dates. Backend templates validate these fields; no raw JSON is required in the page.

## Authoring, display and status hand-off (2026-11-27)

- Credential badges use the API's current revocation and validity state. The consumer page labels a matched statement as Supplier signed, Expired, Revoked, Not yet valid or Status unavailable, shows the revocation reason and keeps the live signature check next to it. A per-certificate summary makes revoked or expired statements visible before the detail.
- The create/edit flow is four explicit steps: Product identity → Details & declarations → Images & evidence → Preview & publish. Details include supply-chain rows and certificate scheme, number, issue date, expiry and credential reference, not only materials and care.
- Public product images can be the passport hero. Any product image has a one-action “Use as public passport cover” control that makes it public and sets it as the cover; the first public image is used when no cover is marked. The consumer header groups brand, product, batch or serial, origin and version.
- Basic schema validation decides whether a draft can be previewed and published. AI review is a separate optional advisory call; an unavailable AI service no longer blocks publication. The preview renders the same consumer view from the saved draft, excludes private files and flags a missing public image.
- Revisions (version 2 and later) require a public update note before preview or publication. The note appears as “What changed in this version”; published version notes remain available to visitors.
- Workspace next steps add a Ready to publish count and list next to ownership review, missing details and certificate-date reminders. Published rows expose the QR download inline, and My products expands each product's batches and current versions in place.
- Supporting documents can be linked to the saved composition, origin, manufacturing, environmental, care and operator sections and to individual certificates. Linked files appear beside the declaration on the consumer page; a changed declaration marks the link for review and blocks publication until confirmed.
- Withdrawn passports keep the public notice, reason and version; historical credentials and chain evidence remain available to authorized operators.

Local acceptance for this round: 156 API tests and Ruff pass; the web type check and production build pass; credential-state and passport-diff scripts pass. Browser checks covered the consumer page with signed, revoked and expired statements, the four-step editor with supply-chain and certificate rows, the publish preview, the cover action, and the workspace next-steps and batch list. This was a local SQLite fixture, not a public deployment.

## Simplified Chinese public passport (2026-11-27)

- `zh` is now a first-class public passport locale. The language switcher shows 中文; `?lang=cn`, `?lang=zh-CN` and `?lang=zh-Hans` are accepted aliases and normalize to `zh`.
- The consumer passport chrome is localized: header and view names, trust label, credential states and verification panel, evidence links, information sources, release notes, withdrawal notice, attachment list, QR download, JSON-LD source, and the product Q&A drawer.
- Dynamic content uses the existing translation endpoint. The prompt names Simplified Chinese explicitly, the translation cache is keyed per language, and the publisher's change note is included in the translated document. In explicit mock mode the provider returns deterministic Chinese for the demo so the local preview is readable without an LLM key.
- Supplier names, certificate identifiers, ISO country codes, GTINs, dates and identifiers remain unchanged. A supplier-provided revocation reason is shown as originally recorded.
- Scope: this round localizes the public passport experience. The authoring workspace, editor, account and operations screens remain English; they are internal tools and can be localized in a following round.

Local verification: 158 API tests and Ruff pass; the web type check and production build pass; the i18n, credential-state and passport-diff scripts pass. Browser checks covered `?lang=zh`, the `cn` alias, translated product/material/care text, the change note, and the Chinese credential states.

## Passport detail layout (2026-11-27)

The public machine-readable passport now uses the detail layout requested in the design brief:

- The standard OriginWeave header and footer frame the page; the global navigation follows the passport language. A compact sticky sub-header carries the `Products / product name` breadcrumb, the GTIN pill, Consumer/Recycler/Regulator tabs, the Export menu (JSON-LD download and browser Print / Save as PDF), the QR disclosure and a compact language dropdown.
- The consumer view is a two-column grid. The left column is sticky on wide screens and holds only the cover image with an ownership badge, the product name, GTIN/batch/serial, the GS1 Digital Link with a copy button, and the in-page anchor menu. The QR and version history are not in this column. A DOM audit confirms one `<aside>`, one `<h1>` and one anchor navigation.
- The right column contains: a separate compact version-change card; material composition with product facts; environmental KPIs (carbon, water, supply-chain steps); the supply-chain timeline followed by certifications and verifiable credentials; a 2/3/4-column images/supporting-files grid with a click-to-preview modal; on-chain anchor status; care and end-of-life; shortened information-source notes; and the collapsed JSON-LD Inspector. Revoked credentials use a separate light-red block with the formatted revocation time and a localized reason; expired credentials use an amber block.
- The consumer, recycler and regulator views receive the same `DPPJsonLd`, cover URL, credentials and anchor proofs from `DPPPage`. The regulator view derives certificate state from `validUntil`/revocation instead of saying “Credential attached”, and all three views show the same carbon, water, GTIN/batch/serial and anchor status.
- The visual tokens are the requested warm off-white `#F6F4EF`, white cards, `#E5E0D5` borders, `#EDE9DF` secondary blocks and forest green `#1E4D3B`. Product codes, GS1 URIs, credential identifiers and hashes use monospace with tabular numerals. GS1 paths stay on one line and scroll horizontally only when necessary. Dates are formatted (`2026-01-10`, `2026-11-26 22:40 UTC`) and never shown as raw ISO strings.
- The footer reserves a 7rem spacer after the footer so the floating “Ask about this product” button cannot cover footer navigation. The editor preview reuses the same component but hides the QR and marks the draft as publisher-declared.
- Real data is used throughout. No facilities, certificates or logos are invented; supplier names and identifiers remain as recorded, and the ownership badge says “Ownership reviewed” only when the public trust record says so. Both English and Chinese chrome are supported, including the regulator/recycler headings and status labels.

Verification: TypeScript and the production build pass; browser checks covered the English and Chinese detail pages, the true 390px mobile viewport, the sticky summary, the language dropdown, the export menu, the QR, the attachment preview modal, the credential cards, the footer/chat-button clearance and the editor preview. API tests remain at 158 passing. The API contract is unchanged.
