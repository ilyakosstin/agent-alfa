namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_refresh extends $.$bog_agentalfa_alfa_web_business_refresh {

		override sub() {
			return [
				... this.client().entries().some( e => e.item_id !== null && ( !e.deep || e.status === 'deep_running' ) ) ? [ this.Deep() ] : [],
				this.Check(),
				... this.status() ? [ this.Status() ] : [],
				... this.error() ? [ this.Error() ] : [],
			]
		}

		override deep_title() {
			return this.client().deep_running() ? 'Агент дорабатывает анализ…' : 'Глубокий анализ'
		}

		override deep_enabled() {
			return !this.client().deep_running()
		}

		override deep() {
			$mol_wire_async( this.client() ).deep()
		}

		override check_title() {
			return this.client().feed()?.pipeline.state === 'running' ? 'Ищем новые события…' : 'Проверить новые'
		}

		override check_enabled() {
			return this.client().feed()?.pipeline.state !== 'running'
		}

		override check() {
			$mol_wire_async( this.client() ).refresh()
		}

		override status() {
			const last = this.client().feed()?.pipeline.last_cycle
			const at = last?.finished ?? last?.started
			return at ? `обновлено ${ $bog_agentalfa_alfa_web_business_when( at ) }` : ''
		}

		override error() {
			return this.client().pending_error()
		}

	}

}
