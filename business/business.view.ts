namespace $.$$ {

	export class $bog_agentalfa_business extends $.$bog_agentalfa_business {

		override tabs() {
			return $bog_agentalfa_business_tabs.map( ( _, index ) => this.Tab( index ) )
		}

		override tab_title( index: number ) {
			return $bog_agentalfa_business_tabs[ index ]
		}

		override tab_current( index: number ) {
			return index === 0
		}

		override tasks() {
			return [ this.Tasks_title(), ... $bog_agentalfa_business_tasks.map( ( _, index ) => this.Task( index ) ) ]
		}

		override task_title( index: number ) {
			return $bog_agentalfa_business_tasks[ index ].title
		}

		override task_count( index: number ) {
			return $bog_agentalfa_business_tasks[ index ].count
		}

		override task_tone( index: number ) {
			return $bog_agentalfa_business_tasks[ index ].tone
		}

		override requests_count() {
			return 9
		}

		override requests() {
			return $bog_agentalfa_business_requests.map( ( _, index ) => this.Request( index ) )
		}

		override request_title( index: number ) {
			return $bog_agentalfa_business_requests[ index ].title
		}

		override request_amount( index: number ) {
			return $bog_agentalfa_business_requests[ index ].amount
		}

		override request_status( index: number ) {
			return $bog_agentalfa_business_requests[ index ].status
		}

		override request_info( index: number ) {
			const row = $bog_agentalfa_business_requests[ index ]
			return `${ row.date } · ${ row.company }`
		}

		override request_step( index: number ) {
			const row = $bog_agentalfa_business_requests[ index ]
			return `${ row.step } из ${ row.steps }`
		}

		override rates() {
			return [ this.Rate_head(), ... $bog_agentalfa_business_rates.map( ( _, index ) => this.Rate( index ) ) ]
		}

		override rate_flag( index: number ) {
			return $bog_agentalfa_business_rates[ index ].flag
		}

		override rate_pair( index: number ) {
			return $bog_agentalfa_business_rates[ index ].pair
		}

		override rate_sell( index: number ) {
			return $bog_agentalfa_business_rates[ index ].sell
		}

		override rate_buy( index: number ) {
			return $bog_agentalfa_business_rates[ index ].buy
		}

	}

}
