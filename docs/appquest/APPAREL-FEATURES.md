# Apparel, currency conversion and demo consultation

## Run the features

Both the Expo demo and the mobile API support apparel What-If previews. For persisted orders, use the mobile API and Expo together. Set `EXPO_PUBLIC_DATA_MODE=live` and point `EXPO_PUBLIC_API_URL` at the mobile API. Apply Alembic revision `0031_apparel` to the dedicated mobile database before starting the updated API. The existing mobile Compose stack runs its migration service before the API.

Exchange rates come from ExchangeRate-API's daily BDT table. The open endpoint needs no key. To use the keyed endpoint, set `EXCHANGE_RATE_API_KEY` in the backend environment. The Expo mock build uses the open endpoint directly. A first successful download enables offline conversion.

## Inputs and results

- Owners choose Apparel during signup or in Business settings. Existing businesses receive Apparel through the migration. Packaging prices and quantities are editable examples for 100 garments. The API calculates the packaging estimate and validates the line items before adding the amount to the existing supplier payment.
- In a new order or an edited draft, choose buyer and supplier currencies independently. The API checks converted amounts against the submitted foreign minor units and dated rate, then preserves the quote in the reviewed order. FX previews move BDT per foreign unit across recorded buyer and supplier exposures. BDT packaging costs stay fixed in an FX preview.
- Fabric is a BDT portion of the supplier total. Fabric price and extra wastage change that portion. Quantity previews keep unit revenue and unit supplier cost constant and require a whole-piece result. Payment delay shifts the buyer receipt. Missing inputs prompt clarification. Production and packaging share the existing supplier payment date. Other apparel cost heads guide entry of the aggregate production cost.
- From an affordability, What-If or packaging result, request a demo consultation. The local service keeps the selected result and booking within the current signed-in business session. The first request progresses to Under Review after 15 seconds and Verified after 30 seconds. The next request ends at Adjusted. Signing out, switching businesses or restarting the app clears these simulated requests.

## Files changed or added

### Mobile API and database

- [backend/.env.example](../../backend/.env.example)
- [backend/compose.yaml](../../backend/compose.yaml)
- [backend/migrations/versions/0031_apparel.py](../../backend/migrations/versions/0031_apparel.py)
- [backend/orderfit_mobile/agent/changes.py](../../backend/orderfit_mobile/agent/changes.py)
- [backend/orderfit_mobile/agent/llm.py](../../backend/orderfit_mobile/agent/llm.py)
- [backend/orderfit_mobile/agent/prompts/whatif.system.md](../../backend/orderfit_mobile/agent/prompts/whatif.system.md)
- [backend/orderfit_mobile/agent/templates.py](../../backend/orderfit_mobile/agent/templates.py)
- [backend/orderfit_mobile/agent/whatif.py](../../backend/orderfit_mobile/agent/whatif.py)
- [backend/orderfit_mobile/api/main.py](../../backend/orderfit_mobile/api/main.py)
- [backend/orderfit_mobile/api/routes/rates.py](../../backend/orderfit_mobile/api/routes/rates.py)
- [backend/orderfit_mobile/api/routes/sector.py](../../backend/orderfit_mobile/api/routes/sector.py)
- [backend/orderfit_mobile/catalog/sectors.json](../../backend/orderfit_mobile/catalog/sectors.json)
- [backend/orderfit_mobile/contracts/costing.py](../../backend/orderfit_mobile/contracts/costing.py)
- [backend/orderfit_mobile/contracts/identity.py](../../backend/orderfit_mobile/contracts/identity.py)
- [backend/orderfit_mobile/contracts/orders.py](../../backend/orderfit_mobile/contracts/orders.py)
- [backend/orderfit_mobile/sectors.py](../../backend/orderfit_mobile/sectors.py)
- [backend/orderfit_mobile/services/evaluations.py](../../backend/orderfit_mobile/services/evaluations.py)
- [backend/orderfit_mobile/services/identity.py](../../backend/orderfit_mobile/services/identity.py)
- [backend/orderfit_mobile/services/orders.py](../../backend/orderfit_mobile/services/orders.py)
- [backend/tests/agent/test_apparel.py](../../backend/tests/agent/test_apparel.py)
- [backend/tests/test_cash_and_verdict_accuracy.py](../../backend/tests/test_cash_and_verdict_accuracy.py)
- [backend/tests/test_mobile_postgres.py](../../backend/tests/test_mobile_postgres.py)
- [backend/tests/test_openapi_contract.py](../../backend/tests/test_openapi_contract.py)

### Expo app

- [mobile/app.json](../../mobile/app.json)
- [mobile/metro.config.js](../../mobile/metro.config.js)
- [mobile/package-lock.json](../../mobile/package-lock.json)
- [mobile/package.json](../../mobile/package.json)
- [mobile/scripts/check-apparel-what-if.mjs](../../mobile/scripts/check-apparel-what-if.mjs)
- [mobile/src/app/(app)/(tabs)/more.tsx](../../mobile/src/app/%28app%29/%28tabs%29/more.tsx)
- [mobile/src/app/(app)/_layout.tsx](../../mobile/src/app/%28app%29/_layout.tsx)
- [mobile/src/app/(app)/deals/\[id\]/index.tsx](../../mobile/src/app/%28app%29/deals/%5Bid%5D/index.tsx)
- [mobile/src/app/(app)/deals/\[id\]/negotiate.tsx](../../mobile/src/app/%28app%29/deals/%5Bid%5D/negotiate.tsx)
- [mobile/src/app/(app)/deals/new.tsx](../../mobile/src/app/%28app%29/deals/new.tsx)
- [mobile/src/app/(app)/more/consultations.tsx](../../mobile/src/app/%28app%29/more/consultations.tsx)
- [mobile/src/app/(app)/more/currency.tsx](../../mobile/src/app/%28app%29/more/currency.tsx)
- [mobile/src/app/(app)/more/request-consultation.tsx](../../mobile/src/app/%28app%29/more/request-consultation.tsx)
- [mobile/src/app/(app)/more/settings.tsx](../../mobile/src/app/%28app%29/more/settings.tsx)
- [mobile/src/app/sign-up.tsx](../../mobile/src/app/sign-up.tsx)
- [mobile/src/components/BusinessSector.tsx](../../mobile/src/components/BusinessSector.tsx)
- [mobile/src/components/ConsultButton.tsx](../../mobile/src/components/ConsultButton.tsx)
- [mobile/src/components/CurrencyFields.tsx](../../mobile/src/components/CurrencyFields.tsx)
- [mobile/src/components/MockApparelWhatIf.tsx](../../mobile/src/components/MockApparelWhatIf.tsx)
- [mobile/src/components/OrderFitting.tsx](../../mobile/src/components/OrderFitting.tsx)
- [mobile/src/components/Packaging.tsx](../../mobile/src/components/Packaging.tsx)
- [mobile/src/components/ResultSummary.tsx](../../mobile/src/components/ResultSummary.tsx)
- [mobile/src/components/StandaloneOrderDraft.tsx](../../mobile/src/components/StandaloneOrderDraft.tsx)
- [mobile/src/components/WhatIfPreview.tsx](../../mobile/src/components/WhatIfPreview.tsx)
- [mobile/src/lib/api/business-sector.ts](../../mobile/src/lib/api/business-sector.ts)
- [mobile/src/lib/api/hooks.ts](../../mobile/src/lib/api/hooks.ts)
- [mobile/src/lib/api/mobile-generated-api.d.ts](../../mobile/src/lib/api/mobile-generated-api.d.ts)
- [mobile/src/lib/auth/session.tsx](../../mobile/src/lib/auth/session.tsx)
- [mobile/src/lib/consultations.tsx](../../mobile/src/lib/consultations.tsx)
- [mobile/src/lib/currency.ts](../../mobile/src/lib/currency.ts)
- [mobile/src/lib/mock/apparel-what-if.ts](../../mobile/src/lib/mock/apparel-what-if.ts)
- [mobile/src/lib/order-costing.ts](../../mobile/src/lib/order-costing.ts)
- [mobile/src/lib/sectors.ts](../../mobile/src/lib/sectors.ts)
- [mobile/src/lib/use-rates.ts](../../mobile/src/lib/use-rates.ts)

### Documentation

- [docs/appquest/APPAREL-FEATURES.md](../../docs/appquest/APPAREL-FEATURES.md)
