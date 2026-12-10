import { test, expect } from '@playwright/test';
import { future, register } from './helpers.mjs';

test('empresa crea un evento y el cliente reserva, ve el tiquete y cancela', async ({ browser }) => {
  const org = await (await browser.newContext()).newPage();
  await register(org, { role: 'COMPANY_OWNER', name: 'Aventuras E2E', email: 'e2e-org@mail.test' });
  await expect(org.getByRole('heading', { name: 'Panel de eventos' })).toBeVisible();
  await org.goto('/#/events/new');
  await org.fill('#eTitle', 'Rafting E2E'); await org.fill('#eDate', future(15));
  await org.fill('#ePrice', '120000'); await org.fill('#eCapacity', '4');
  await org.click('#saveEvent');
  await expect(org.locator('#eventName')).toHaveText('Rafting E2E');

  const cli = await (await browser.newContext()).newPage();
  await register(cli, { name: 'Jose Perez', email: 'e2e-cli@mail.test' });
  await expect(cli.locator('#mainNav .nav-link')).toHaveText(['Inicio', 'Eventos', 'Sitios populares', 'Comunidad', 'Recomendaciones', 'Mi historial', 'Perfil']);
  await cli.goto('/#/events');
  await cli.fill('#fQ', 'rafting');
  await cli.press('#fQ', 'Enter');
  await cli.getByRole('link', { name: 'Ver detalle' }).first().click();
  await cli.selectOption('#bKind', 'PAREJA');
  await cli.click('#quoteBtn');
  await expect(cli.locator('#quoteTotal')).toContainText('228.000');            // 2 x 120.000 menos 5%
  await cli.click('#reserveBtn');
  await expect(cli.locator('#ticketCode')).toHaveText(/^ER-[0-9A-F]{10}$/);
  await cli.goto('/#/history');
  await cli.getByRole('button', { name: 'Cancelar reserva' }).click();
  await expect(cli.getByText('Cancelada').first()).toBeVisible();

  await org.goto('/#/ledger');
  await expect(org.getByText('Cancelación (reverso)')).toBeVisible();
});

test('buscador de asistentes sin tildes, comunidad sin datos sensibles y rutas protegidas', async ({ browser }) => {
  const org = await (await browser.newContext()).newPage();
  await register(org, { role: 'COMPANY_OWNER', name: 'Org Busqueda', email: 'e2e-busq@mail.test' });
  await org.goto('/#/events/new');
  await org.fill('#eTitle', 'Cata de cafe'); await org.fill('#eDate', future(9)); await org.fill('#ePrice', '50000'); await org.fill('#eCapacity', '10');
  await org.click('#saveEvent');
  const id = org.url().match(/events\/(\w+)\/manage/)[1];

  const cli = await (await browser.newContext()).newPage();
  await register(cli, { name: 'María Gómez', email: 'e2e-maria@mail.test' });
  await cli.goto(`/#/events/${id}`);
  await cli.click('#reserveBtn');
  await expect(cli.locator('#ticketCode')).toBeVisible();

  await org.goto(`/#/events/${id}/manage`);
  await org.fill('#resQ', 'MARIA GOMEZ'); await org.press('#resQ', 'Enter');
  await expect(org.locator('#resCount')).toHaveText('1 de 1');

  const guest = await (await browser.newContext()).newPage();
  await guest.goto('/#/community');
  await expect(guest.getByText('María Gómez')).toBeVisible();
  const body = await guest.locator('#app').innerText();
  expect(body).not.toContain('@mail.test');
  await guest.goto('/#/history');
  await expect(guest).toHaveURL(/#\/auth/);
});
