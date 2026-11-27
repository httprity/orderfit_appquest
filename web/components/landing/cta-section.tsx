import Link from "next/link";
import { LiquidSculpture } from "@/components/ui/liquid-sculpture-hero";

export function CtaSection() {
  return (
    <section className="py-16 md:py-24 bg-[#F7F6F5]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        {/* Updates CTA Light Card */}
        <div className="rounded-4xl bg-white border border-[#ECEAE4] text-[#1A1A1A] px-4 pt-10 pb-6 sm:px-8 sm:pt-16 sm:pb-8 lg:px-12 lg:pt-20 lg:pb-10 text-center shadow-sm overflow-hidden">
          <div className="max-w-3xl mx-auto flex flex-col items-center">
            <h2 className="font-heading font-medium text-2xl sm:text-4xl md:text-[3rem] leading-[110%] tracking-tight text-[#1A1A1A] mb-4 break-words">
              Insights in your inbox
            </h2>

            <p className="font-sans text-base sm:text-lg text-[#526975] leading-relaxed max-w-xl mx-auto mb-6 font-normal">
              OrderFit newsletter updates on order feasibility, working capital insights, and supply chain trends are not available yet.
            </p>

            <div className="inline-flex flex-wrap items-center justify-center gap-3 mb-2">
              <span className="inline-flex items-center px-4 py-2 rounded-full bg-[#FAF9F7] text-[#526975] border border-[#ECEAE4] text-xs font-medium font-sans">
                Newsletter sign-up is currently unavailable
              </span>
              <Link
                href="/auth/signup"
                className="rounded-full tracking-wider font-sans font-semibold px-6 py-2.5 bg-[#004D3B] text-[#FFFAEC] hover:bg-[#00382B] active:bg-[#00261D] uppercase text-xs transition-all shadow-xs"
              >
                Create workspace
              </Link>
            </div>
          </div>

          {/* Liquid Sculpture inside card under the form with transparent background */}
          <div className="w-full mt-4 sm:mt-6 flex justify-center items-center bg-transparent">
            <LiquidSculpture
              background="transparent"
              imageBackground="#EAE9E7"
              className="h-64 sm:h-80 md:h-96 lg:h-[420px] w-full max-w-5xl mx-auto bg-transparent"
              sculptureScale={1.05}
              interactive={true}
              ambient={true}
            />
          </div>
        </div>
      </div>
    </section>
  );
}
