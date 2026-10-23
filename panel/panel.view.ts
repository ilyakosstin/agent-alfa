namespace $.$$ {

	const titles: Record< string, string > = {
		companies: 'Компании',
		data: 'Мок-данные',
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
