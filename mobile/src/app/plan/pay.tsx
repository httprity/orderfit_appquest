import { PlaceholderScreen } from '@/components/placeholder-screen';

/**
 * CaaS two-step charge: start (Applink SMSes an OTP, nothing charged) → enter OTP → submitted.
 * Show "paid" only after the backend settles it from the charging notification.
 */
export default function Pay() {
  return (
    <PlaceholderScreen
      title="Pay with mobile balance"
      purpose="A pre-agreed BDT amount for one action, confirmed with an OTP, settled when Applink notifies the backend."
      tasks={['FE-09', 'BE-06']}
      endpoints={['POST /api/v1/applink/charges (proposed)', 'POST /api/v1/applink/charges/{id}/otp (proposed)', 'GET /api/v1/applink/charges/{id} (proposed)']}
    />
  );
}
