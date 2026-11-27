export async function saveReportPdf(evaluationId: string, pdf: ArrayBuffer): Promise<void> {
  const url = URL.createObjectURL(new Blob([pdf], { type: 'application/pdf' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'decision-report-' + evaluationId + '.pdf';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
