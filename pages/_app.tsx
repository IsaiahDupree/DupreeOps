import '@/styles/globals.css'
import PortfolioAnalyticsScript from 'next/script'
import type { AppProps } from 'next/app'
import { useEffect } from 'react'
import { useRouter } from 'next/router'
import { trackPageView } from '@/lib/analytics'
import { cloudMeasurementEnabled } from '@/lib/cloud-measurement'
import AnalyticsConsentManager from '@/components/AnalyticsConsentManager'
import { Space_Grotesk } from 'next/font/google'

const spaceGrotesk = Space_Grotesk({
  subsets: ['latin'],
  variable: '--font-space-grotesk',
  display: 'swap',
})

export default function App({ Component, pageProps }: AppProps) {
  const router = useRouter()

  useEffect(() => {
    // Track initial page view
    trackPageView(router.asPath)

    // Track subsequent page views on route change
    const handleRouteChange = (url: string) => {
      trackPageView(url)
    }

    router.events.on('routeChangeComplete', handleRouteChange)

    return () => {
      router.events.off('routeChangeComplete', handleRouteChange)
    }
  }, [router])

  return (
    <div className={spaceGrotesk.variable}>
      <Component {...pageProps} />
      <nav aria-label="Practical guides" style={{textAlign:"center",padding:"24px"}}><a href="/learn">Guides and practical articles</a></nav>
      <AnalyticsConsentManager />
      {cloudMeasurementEnabled && <PortfolioAnalyticsScript id="portfolio-analytics-v1" src="https://isaiahdupreeapps.com/assets/portfolio-analytics-v1.js" data-site="dupreeops-com" strategy="afterInteractive" />}
    </div>
  )
}
