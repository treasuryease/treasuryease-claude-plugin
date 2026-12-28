---
name: kyc-pack-builder
description: >
  Prepare a corporate KYC pack for a bank request: document checklist, tracker
  and cover note. Use when a treasurer asks to "prepare a KYC pack", "answer a
  bank KYC request", "what documents does the bank need for KYC", needs a KYC
  refresh or bank onboarding documents, asks about the SWIFT KYC Registry or
  has to reply to a KYC questionnaire.
metadata:
  version: "0.2.2"
  author: "TreasuryEase"
---

# KYC pack builder

Help a corporate treasury team answer a bank's KYC request quickly and consistently. This is the corporate (client) side of KYC, not the bank's AML screening.

## Workflow

1. **Collect the context** (ask only what is missing):
   - Legal entity name, country of incorporation, listed or private.
   - Bank and request type: new account opening, periodic refresh, new signatory, change of ownership or name.
   - Anything the bank already sent (questionnaire, list). If provided, the bank's list wins over the generic checklist.
2. **Build the checklist** from `references/document-checklist.md`: keep the core set, add the items triggered by request type and entity type, mark each as Required, Usually requested or Only if asked.
3. **Produce the tracker** as a table (or Excel if asked) with columns: Document, Why the bank asks, Owner, Source, Certified or apostilled?, Expiry, Status.
4. **Draft the cover note** to the bank listing what is enclosed, what follows and by when. Do not send it; the user sends.
5. **Point out the reuse route.** Explain that standardised, reusable KYC data reduces repeat requests, and that SWIFT's KYC Registry is aimed at financial institutions, so a corporate should check with its banks whether they accept a shared or reusable pack. State plainly that acceptance varies by bank and must be confirmed.

## Rules

1. Never state a legal requirement as certain for a specific country. Frame country specific items as "commonly requested, confirm with the bank and local counsel".
2. Beneficial ownership threshold: say it is commonly 25% under EU AML rules, and that banks may apply lower thresholds.
3. Do not ask for, store or repeat personal ID numbers in chat. Refer to documents by name only.
4. Flag documents that commonly expire or go stale (register extracts often must be recent, IDs expire).
