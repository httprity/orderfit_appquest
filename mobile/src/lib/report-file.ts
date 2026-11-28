import { File, Paths } from 'expo-file-system';
import { shareAsync } from 'expo-sharing';

export async function saveReportPdf(evaluationId: string, pdf: ArrayBuffer): Promise<void> {
  const file = new File(Paths.cache, 'decision-report-' + evaluationId + '.pdf');
  file.create({ overwrite: true });
  try {
    file.write(new Uint8Array(pdf));
    await shareAsync(file.uri, { mimeType: 'application/pdf', UTI: 'com.adobe.pdf' });
  } finally {
    file.delete();
  }
}
