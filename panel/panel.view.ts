namespace $.$$ {

	const titles: Record< string, string > = {
		companies: 'Компании',
		data: 'Мок-данные',
		rating: 'Рейтинг сюжетов',
		launch: 'Запустить агента',
		runs: 'Прогоны',
	}

	export class $bog_agentalfa_panel extends $.$bog_agentalfa_panel {

		override Spread_default() {
			return this.Companies()
		}

		override section_title( id: string ) {
			return titles[ id ] ?? id
		}

		/** Экран клиента «Альфа-Бизнес»: на дев-сервере MAM — соседний модуль, на сервере — корень сайта. */
		override client_uri() {
			return this.$.$mol_dom_context.location.port === '9080' ? '../../business/-/index.html' : '/'
		}

		override now_text() {
			return `«Сейчас»: ${ $bog_agentalfa_panel_date( this.Api().meta().now ) }`
		}

		override llm_text() {
			return this.Api().meta().llm_configured ? 'LLM настроена' : 'LLM не настроена — только заглушка'
		}

		override llm_tone() {
			return this.Api().meta().llm_configured ? 'ok' : 'warn'
		}

	}

}
