namespace $.$$ {

	// текущие agent run пользователя на главной (под информацией о счетах)
	export class $bog_agentalfa_alfa_web_business_runs extends $.$bog_agentalfa_alfa_web_business_runs {

		override parts() {
			return this.client().my_run().state === 'running' ? [ this.Title(), this.Text(), this.Open() ] : []
		}

		override run_id() {
			return this.client().my_run().run_id ?? ''
		}

	}

}
