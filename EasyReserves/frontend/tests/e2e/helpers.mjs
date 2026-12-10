export const future = (days) => new Date(Date.now() + days * 86400000).toISOString().slice(0, 16);

export async function register(page, { role = 'CLIENT', name, email, companyType = 'EVENTS' }) {
  await page.goto('/#/auth?tab=register');
  if (role === 'COMPANY_OWNER') {
    await page.selectOption('#regRole', 'COMPANY_OWNER');
    await page.selectOption('#rCompanyType', companyType);
    await page.fill('#rOwnerName', 'Dueno Prueba');
    await page.fill('#rTaxId', '900123456');
  }
  await page.fill('#rName', name);
  await page.fill('#rEmail', email);
  await page.fill('#rPass', 'ClaveSegura123');
  // sin red hacia el catalogo geografico publico se cae a la captura manual; con red se escribe igual
  const manual = page.locator('#rCountryText');
  if (await manual.isVisible().catch(() => false)) { await manual.fill('Colombia'); await page.fill('#rRegionText', 'Valle del Cauca'); }
  else { await page.selectOption('#rCountry', { label: 'Colombia' }); await page.locator('#rRegion').selectOption({ index: 1 }); }
  await page.fill('#rCity', 'Cali');
  await page.fill('#rZone', 'Pance');
  await page.click('#registerBtn');
  await page.fill('#cCode', '123456');
  await page.press('#cCode', 'Enter');
  await page.waitForSelector('#logoutBtn');
}
