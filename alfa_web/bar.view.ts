namespace $.$$ {

	export class $bog_agentalfa_alfa_web_bar extends $.$bog_agentalfa_alfa_web_bar {

		share( value: number ) {
			return Math.max( 0, Math.min( 1, value / ( this.max() || 1 ) ) ) * 100
		}

		override width_css() {
			return `${ this.width() }px`
		}

		override fill() {
			return `${ this.share( this.value() ) }%`
		}

		override label_text() {
			return this.label() || this.value().toFixed( 2 )
		}

		override parts() {
			return [ this.Fill(), ... this.marks().map( ( _, index ) => this.Mark( index ) ), this.Label() ]
		}

		override mark_left( index: number ) {
			return `${ this.share( this.marks()[ index ] as number ) }%`
		}

	}

}
