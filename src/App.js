import React from "react";
import ReactDOM from "react-dom/client";
import {Header} from "./components/Header";
import { FakeHeader } from "./components/Header";
import Body from "./components/Body";
import Footer from "./components/Footer";
import { createBrowserRouter, Outlet, RouterProvider } from "react-router-dom";
import About from "./components/About";
import Contact from "./components/Contact";
import Error from "./components/Error";
import RestaurantsMenu from "./components/RestaurantsMenu";
import Cart from "./components/Cart";
import { CartProvider } from "./utils/CartContext";
import { AuthProvider } from "./utils/AuthContext";
import {
  LoginPage,
  ProfilePage,
  ProtectedRoute,
  SignUpPage,
} from "./components/AuthPages";


const AppLayout = () => {
  return ( 
    <div>
      <Header />
      <FakeHeader/>
      <Outlet />
      <Footer />
    </div>
  );
};

const appRouter = createBrowserRouter([
  {
    path:"/",
    element:<AppLayout/>,
    children:[
    {
      path:"/",
      element:<Body/>,
    },
  {
    path:"/about",
    element:<About/>,
  },
  {
    path:"/contact",
    element:<Contact/>,
  },
  {
    path:"/restaurant/:resId",
    element:<RestaurantsMenu/>,
  },
  {
    path:"/cart",
    element:<Cart/>,
  },
  {
    path:"/login",
    element:<LoginPage/>,
  },
  {
    path:"/signup",
    element:<SignUpPage/>,
  },
  {
    path:"/profile",
    element:<ProtectedRoute><ProfilePage/></ProtectedRoute>,
  }
],
errorElement:<Error/>,
  },
]);
const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <AuthProvider>
    <CartProvider>
      <RouterProvider router={appRouter}/>
    </CartProvider>
  </AuthProvider>
);