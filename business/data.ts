namespace $ {

	/** Демо-данные экрана: вымышленные компании и суммы, как на макете организаторов. */

	export const $bog_agentalfa_business_tasks = [
		{ title: 'Подписать и отправить', count: 1, tone: 'alert' },
		{ title: 'В работе у банка', count: 7, tone: 'alert' },
		{ title: 'Отклонённые', count: 4, tone: 'alert' },
		{ title: 'Черновики', count: 1, tone: '' },
		{ title: 'Оплатить', count: 1, tone: '' },
		{ title: 'Доработать', count: 0, tone: 'off' },
		{ title: 'Принять предложение', count: 3, tone: '' },
	]

	export const $bog_agentalfa_business_requests = [
		{ title: 'Лизинг', amount: '75 000 ₽', status: 'На подпись', date: '09.04.2026', company: 'ООО «Центрсвет Бутово»', step: 2, steps: 5 },
		{ title: 'Факторинг', amount: '1 200 000 ₽', status: 'На проверке', date: '07.04.2026', company: 'ООО «Город Нагатино»', step: 3, steps: 5 },
		{ title: 'Кредит на оборот', amount: '15 000 000 ₽', status: 'Черновик', date: '02.04.2026', company: 'ООО «Центрсвет Бутово»', step: 1, steps: 5 },
	]

	export const $bog_agentalfa_business_rates = [
		{ pair: 'CNY/RUB', flag: '🇨🇳', sell: '9,97', buy: '11,07' },
		{ pair: 'EUR/RUB', flag: '🇪🇺', sell: '90,37', buy: '91,47' },
		{ pair: 'USD/RUB', flag: '🇺🇸', sell: '78,12', buy: '79,40' },
	]

	export const $bog_agentalfa_business_tabs = [ 'Сводка', 'Остатки по компаниям', 'Мультибанк', 'Металлы' ]

}

namespace $ {

	/** Разделы меню интернет-банка, которые в прототипе показываются заглушкой. */
	export const $bog_agentalfa_business_sections: Record< string, string > = {
		all: 'Все сервисы', requests: 'Заявки', payment: 'Новый платёж', operations: 'Лента операций',
		pending: 'Платежи в работе', registries: 'Импорт реестров', statement: 'Выписка', accounts: 'Счета',
		partners: 'Контрагенты', certificates: 'Справки', invoices: 'Счета на оплату', cards: 'Карты',
		tenders: 'Госзакупки', menu: 'Настроить меню',
	}

}
