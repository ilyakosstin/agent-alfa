namespace $.$$ {

	// вход в agent run из «Новостей для бизнеса»: запуск подтверждается на странице агента, поэтому здесь только ссылка
	export class $bog_agentalfa_alfa_web_business_agent extends $.$bog_agentalfa_alfa_web_business_agent {

		mine() {
			return this.client().my_run()
		}

		override text() {
			switch( this.mine().state ) {
				case 'running': return `Агент работает: ${ this.mine().percent ?? 0 }%. Ход анализа — на странице агента.`
				case 'done': return 'Глубокий анализ готов. Результат хранится 30 минут.'
				default: return 'Агент глубже разберёт самые релевантные сюжеты: как они вместе влияют на бизнес и какие возможности дают. После него можно задавать вопросы.'
			}
		}

		override run_id() {
			return [ 'running', 'done' ].includes( this.mine().state ) ? this.mine().run_id ?? 'new' : 'new'
		}

		override go_title() {
			return this.mine().state === 'running' ? 'Открыть ход анализа →' : this.mine().state === 'done' ? 'Открыть результат →' : 'Провести глубокий анализ →'
		}

	}

}
