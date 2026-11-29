// Usage: node render_pdf.js report.html report.pdf [header_footer.json]
// Renders the flowing report to A4 PDF with a running header and page-numbered footer.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
(async () => {
  const [,, html, pdf, hfPath] = process.argv;
  const hf = hfPath ? JSON.parse(fs.readFileSync(hfPath, 'utf8')) : null;
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('file://' + path.resolve(html));
  await p.pdf({
    path: pdf, format: 'A4', printBackground: true, preferCSSPageSize: true,
    displayHeaderFooter: !!hf, headerTemplate: hf ? hf.header : '', footerTemplate: hf ? hf.footer : '',
  });
  await b.close();
  console.log('pdf written:', pdf);
})();
