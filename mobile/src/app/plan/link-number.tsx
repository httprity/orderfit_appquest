import { PlaceholderScreen } from '@/components/placeholder-screen';

/**
 * Applink OTP flow: number → consent (plan, BDT amount, frequency shown) → OTP → subscribed.
 * This activates a subscription; it does not sign the user in.
 */
export default function LinkNumber() {
  return (
    <PlaceholderScreen
      title="Link your Banglalink number"
      purpose="Enter your number, agree to the shown price, then type the PIN Applink sends by SMS."
      tasks={['FE-09', 'BE-05']}
      endpoints={['POST /api/v1/applink/subscription/otp (proposed)', 'POST /api/v1/applink/subscription/otp/verify (proposed)']}
    />
  );
}
