namespace $.$$ {

	export class $bog_agentalfa_alfa_web_message extends $.$bog_agentalfa_alfa_web_message {

		data() {
			return this.answer() as unknown as $bog_agentalfa_alfa_web_dto_answer | null
		}

		override answer_text() {
			return this.thinking() ? 'Агент думает…' : this.data()?.text ?? ''
		}

		override answer_claims() {
			return this.data()?.claims ?? []
		}

	}

}
