namespace $.$$ {

	const titles: Record< string, string > = {
		home: 'Обзор',
		pipeline: 'Фоновая обработка',
		update: 'Обновление новостей',
		companies: 'Компании',
		data: 'Данные',
		kb: 'База знаний Альфы',
		rating: 'Рейтинг сюжетов',
		launch: 'Запустить агента',
		runs: 'Прогоны',
		parser_articles: 'Новости парсера',
		parser_overview: 'Парсер: обзор',
		parser_sources: 'Парсер: источники',
		parser_llm: 'Парсер: расход LLM',
	}

	export class $bog_agentalfa_alfa_web_console extends $.$bog_agentalfa_alfa_web_console {

		// заголовок вкладки браузера по открытому разделу консоли
		override page_title() {
			const section = this.$.$mol_state_arg.value( 'section' ) ?? 'pipeline'
			return `${ titles[ section ] ?? 'Консоль' } — Консоль разработчика`
		}

		override Spread_default() {
			return this.Home()
		}

		override section_title( id: string ) {
			if( id === 'pipeline' ) {
				const unread = this.api().pipeline_status().unread_notifications
				return unread ? `${ titles[ id ] } (${ unread })` : titles[ id ]
			}
			return titles[ id ] ?? id
		}

		override pipe_text() {
			const s = this.api().pipeline_status()
			return s.state === 'running' ? `Фон: цикл #${ s.cycle?.id } идёт` : s.state === 'idle' ? 'Фон: включён' : 'Фон: выключен'
		}

		override pipe_tone() {
			const s = this.api().pipeline_status()
			return s.state === 'disabled' ? 'warn' : 'ok'
		}

		override parser_up() {
			return Boolean( this.api().meta().news?.up )
		}

		override parser_agent_base() {
			return this.api().base()
		}

		override parser_text() {
			const mode = this.Parser().mode()
			if( mode === 'mock' ) return 'Мок-данные парсера (не настоящие статьи)'
			return this.parser_up() ? 'Парсер доступен: настоящие статьи' : 'Парсер недоступен'
		}

		override parser_tone() {
			return this.Parser().mode() === 'live' && this.parser_up() ? 'ok' : 'warn'
		}

		override now_text() {
			return `«Сейчас»: ${ $bog_agentalfa_alfa_web_date( this.api().meta().now ) }`
		}

		override llm_text() {
			return this.api().meta().llm_configured ? 'LLM настроена' : 'LLM не настроена — только заглушка'
		}

		override llm_tone() {
			return this.api().meta().llm_configured ? 'ok' : 'warn'
		}

	}

}
