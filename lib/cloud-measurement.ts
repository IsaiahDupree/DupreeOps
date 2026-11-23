// A build-time technical switch. Enabling cloud measurement still requires
// authorization for the specific cloud workload and expense.
export const cloudMeasurementEnabled =
  process.env.NEXT_PUBLIC_CLOUD_MEASUREMENT_ENABLED === 'true'
