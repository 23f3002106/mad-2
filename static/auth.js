const app = Vue.createApp({
    data() {
        return {
            page: 'login', // login or register

            // login data
            loginData: {
                username: '',
                password: ''
            },

            // register data
            registerData: {
                email: '',
                username: '',
                password: '',
                contact: '',
                address: ''
            },

            message: ''
        }
    },

    methods: {
        async login() {
            const formData = new FormData();
            formData.append('username', this.loginData.username);
            formData.append('password', this.loginData.password);

            const res = await fetch('/login', {
                method: 'POST',
                body: formData
            });

            if (res.redirected) {
                window.location.href = res.url;
            } else {
                this.message = await res.text();
            }
        },

        async register() {
            const formData = new FormData();
            for (let key in this.registerData) {
                formData.append(key, this.registerData[key]);
            }

            const res = await fetch('/register', {
                method: 'POST',
                body: formData
            });

            if (res.redirected) {
                this.page = 'login';
                this.message = "Registration successful! Please login.";
            } else {
                this.message = await res.text();
            }
        }
    },

    template: `
    <div class="container mt-5" style="max-width: 500px;">

        <h2 class="text-center mb-4">Hospital Management System</h2>

        <div v-if="message" class="alert alert-warning">
            {{ message }}
        </div>

        <!-- LOGIN -->
        <div v-if="page === 'login'" class="card p-4 shadow">
            <h4 class="mb-3">Login</h4>

            <input v-model="loginData.username" class="form-control mb-3" placeholder="Username">
            <input v-model="loginData.password" type="password" class="form-control mb-3" placeholder="Password">

            <button @click="login" class="btn btn-primary w-100">Login</button>

            <p class="mt-3 text-center">
                New user?
                <a href="#" @click.prevent="page='register'">Register here</a>
            </p>
        </div>

        <!-- REGISTER -->
        <div v-if="page === 'register'" class="card p-4 shadow">
            <h4 class="mb-3">Patient Registration</h4>

            <input v-model="registerData.email" type="email" class="form-control mb-2" placeholder="Email">
            <input v-model="registerData.username" class="form-control mb-2" placeholder="Username">
            <input v-model="registerData.password" type="password" class="form-control mb-2" placeholder="Password">
            <input v-model="registerData.contact" class="form-control mb-2" placeholder="Contact">
            <input v-model="registerData.address" class="form-control mb-3" placeholder="Address">

            <button @click="register" class="btn btn-success w-100">Register</button>

            <p class="mt-3 text-center">
                Already have an account?
                <a href="#" @click.prevent="page='login'">Login</a>
            </p>
        </div>

    </div>
    `
});

app.mount('#app');