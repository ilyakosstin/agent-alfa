namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_disclaimer extends $.$bog_agentalfa_alfa_web_business_disclaimer {

		override text() {
			const latest = this.client().latest()
			const text = latest?.digest.disclaimer ?? 'Аналитика не является инвестиционной рекомендацией.'
			return latest?.stub ? `${ text } Подборка собрана в демо-режиме без LLM.` : text
		}

	}

}
